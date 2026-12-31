#!/usr/bin/env python3
"""Signature scan estático para ROMs GBA, sin dependencias externas.

El patrón se escribe como bytes hexadecimales separados por espacios.  `??`, `*`
o `.` representan un byte cualquiera; `A?` y `?F` representan comodines de nibble.
El resultado siempre conserva el offset de archivo; la dirección CPU es opcional
porque su mapeo depende de la ROM y no debe suponerse.

La puntuación es una heurística de prioridad, no una prueba de identidad:

    score = 100 * (bytes_exactos / longitud) / max(1, número_de_coincidencias)

Una coincidencia única con todos los bytes exactos puntúa 100. Se calcula el
número total de coincidencias aunque la salida esté limitada.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from typing import Iterator, Sequence


_HEX = frozenset("0123456789abcdefABCDEF")
_WILDCARD = frozenset("?* .")


class PatternError(ValueError):
    """El patrón no tiene sintaxis válida."""


@dataclass(frozen=True)
class PatternByte:
    value: int
    mask: int = 0xFF

    @property
    def exact(self) -> bool:
        return self.mask == 0xFF

    @property
    def wildcard(self) -> bool:
        return self.mask != 0xFF

    def matches(self, value: int) -> bool:
        return (value & self.mask) == (self.value & self.mask)

    def __str__(self) -> str:
        if self.mask == 0:
            return "??"
        if self.mask == 0xF0:
            return f"{self.value & 0xF0:02X}?"
        if self.mask == 0x0F:
            return f"?{self.value & 0x0F:X}"
        return f"{self.value:02X}"


@dataclass(frozen=True)
class Pattern:
    bytes: tuple[PatternByte, ...]

    def __post_init__(self) -> None:
        if not self.bytes:
            raise PatternError("el patrón está vacío")

    @property
    def length(self) -> int:
        return len(self.bytes)

    @property
    def fixed_bytes(self) -> int:
        return sum(byte.exact for byte in self.bytes)

    @property
    def wildcards(self) -> int:
        return self.length - self.fixed_bytes

    def matches_at(self, data: bytes, offset: int) -> bool:
        if offset < 0 or offset + self.length > len(data):
            return False
        return all(
            byte.matches(data[offset + index])
            for index, byte in enumerate(self.bytes)
        )

    def __str__(self) -> str:
        return " ".join(str(byte) for byte in self.bytes)


def _parse_token(token: str) -> list[PatternByte]:
    token = token.strip().lower()
    if token.startswith("0x"):
        token = token[2:]
    if not token:
        raise PatternError("token vacío")

    # También se acepta una cadena compacta como AABB??CC.
    if len(token) > 2:
        if len(token) % 2:
            raise PatternError(f"token compacto de longitud impar: {token!r}")
        if all(char in _HEX or char in _WILDCARD for char in token):
            return [
                _parse_token(token[index : index + 2])[0]
                for index in range(0, len(token), 2)
            ]
        raise PatternError(f"token inválido: {token!r}")

    if token in {"?", "*", "."}:
        return [PatternByte(0, 0)]
    if len(token) != 2:
        raise PatternError(f"se esperaba un byte de dos dígitos: {token!r}")
    if all(char in _HEX for char in token):
        return [PatternByte(int(token, 16))]
    if all(char in _HEX or char in "?*" for char in token):
        high, low = token
        if high in "?*" and low in "?*":
            return [PatternByte(0, 0)]
        if high in "?*":
            return [PatternByte(int(low, 16), 0x0F)]
        if low in "?*":
            return [PatternByte(int(high, 16) << 4, 0xF0)]
    raise PatternError(f"token inválido: {token!r}")


def parse_pattern(text: str) -> Pattern:
    """Convierte una descripción textual en una patrón con comodines."""
    # Los comentarios de línea permiten guardar firmas junto al decomp.
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    tokens = [token for token in re.split(r"[\s,]+", text.strip()) if token]
    if not tokens:
        raise PatternError("el patrón está vacío")
    parsed: list[PatternByte] = []
    for token in tokens:
        parsed.extend(_parse_token(token))
    return Pattern(tuple(parsed))


def _coerce_pattern(pattern: Pattern | str) -> Pattern:
    return parse_pattern(pattern) if isinstance(pattern, str) else pattern


def iter_matches(
    data: bytes,
    pattern: Pattern | str,
    start: int = 0,
    end: int | None = None,
) -> Iterator[int]:
    """Yields todos los offsets que cumplen el patrón en `[start, end)`."""
    pattern = _coerce_pattern(pattern)
    end = len(data) if end is None else min(end, len(data))
    start = max(0, start)
    last_start = end - pattern.length
    if last_start < start:
        return

    # Anclarse en el byte exacto más raro evita recorrer todo el ROM para la
    # mayoría de firmas.  Si no hay bytes exactos se hace un recorrido lineal.
    exact = [
        (index, byte)
        for index, byte in enumerate(pattern.bytes)
        if byte.exact
    ]
    anchor_index: int | None = None
    anchor: PatternByte | None = None
    anchor_count: int | None = None
    for index, byte in exact:
        count = data.count(bytes([byte.value]), start, end)
        if anchor_count is None or count < anchor_count:
            anchor_index, anchor, anchor_count = index, byte, count
        if count == 0:
            return

    if anchor is not None and anchor_index is not None:
        needle = bytes([anchor.value])
        search_position = start
        while search_position < end:
            anchor_position = data.find(needle, search_position, end)
            if anchor_position < 0:
                break
            position = anchor_position - anchor_index
            if position > last_start:
                break
            if position >= start and pattern.matches_at(data, position):
                yield position
            search_position = anchor_position + 1
        return

    for position in range(start, last_start + 1):
        if pattern.matches_at(data, position):
            yield position


def find_matches(
    data: bytes,
    pattern: Pattern | str,
    start: int = 0,
    end: int | None = None,
    limit: int | None = None,
) -> list[int]:
    """Devuelve una lista de offsets; `limit` sólo limita la lista, no el scan."""
    if limit is not None and limit < 0:
        raise ValueError("limit no puede ser negativo")
    result: list[int] = []
    for offset in iter_matches(data, pattern, start=start, end=end):
        if limit is None or len(result) < limit:
            result.append(offset)
    return result


@dataclass(frozen=True)
class ScanResult:
    pattern: Pattern
    offsets: tuple[int, ...]
    total_matches: int
    score: float

    @property
    def unique(self) -> bool:
        return self.total_matches == 1

    def as_dict(self, address_base: int | None = None) -> dict:
        candidates = []
        for offset in self.offsets:
            item = {"offset": f"0x{offset:08X}"}
            if address_base is not None:
                item["cpu_address"] = f"0x{address_base + offset:08X}"
            candidates.append(item)
        return {
            "pattern": str(self.pattern),
            "length": self.pattern.length,
            "fixed_bytes": self.pattern.fixed_bytes,
            "wildcards": self.pattern.wildcards,
            "total_matches": self.total_matches,
            "unique": self.unique,
            "score": round(self.score, 6),
            "candidates": candidates,
        }


def scan(
    data: bytes,
    pattern: Pattern | str,
    start: int = 0,
    end: int | None = None,
    max_results: int | None = 100,
) -> ScanResult:
    """Escanea completa y conserva como máximo `max_results` candidatos."""
    pattern = _coerce_pattern(pattern)
    if max_results is not None and max_results < 0:
        raise ValueError("max_results no puede ser negativo")
    offsets: list[int] = []
    total = 0
    for offset in iter_matches(data, pattern, start=start, end=end):
        if max_results is None or len(offsets) < max_results:
            offsets.append(offset)
        total += 1
    specificity = pattern.fixed_bytes / pattern.length
    score = 100.0 * specificity / total if total else 0.0
    return ScanResult(pattern, tuple(offsets), total, score)


def _integer(value: str) -> int:
    try:
        return int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"entero inválido: {value!r}") from exc


def _default_rom() -> Path:
    candidates = [
        Path("rom/in/base.gba"),
        Path("rom/Mega Man Zero 3 (USA).gba"),
        Path("Mega Man Zero 3 (USA).gba"),
    ]
    return next((path for path in candidates if path.is_file()), candidates[-1])


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=_default_rom())
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pattern", help="bytes con comodines, por ejemplo 'F0 B5 ?? 00'")
    source.add_argument("--pattern-file", type=Path, help="archivo de texto; '-' = stdin")
    parser.add_argument("--start", type=_integer, default=0)
    parser.add_argument("--end", type=_integer)
    parser.add_argument("--address-base", type=_integer, help="p. ej. 0x08000000; opcional")
    parser.add_argument("--max-results", type=int, default=100)
    parser.add_argument("--all", action="store_true", help="conserva todos los candidatos")
    parser.add_argument("--json", action="store_true", help="salida JSON")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.pattern_file is not None:
            if str(args.pattern_file) == "-":
                pattern_text = sys.stdin.read()
            else:
                pattern_text = args.pattern_file.read_text(encoding="utf-8")
        else:
            pattern_text = args.pattern
        pattern = parse_pattern(pattern_text)
        data = args.rom.read_bytes()
        result = scan(
            data,
            pattern,
            start=args.start,
            end=args.end,
            max_results=None if args.all else args.max_results,
        )
    except (OSError, PatternError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    payload = result.as_dict(args.address_base)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"pattern: {result.pattern}")
        print(
            f"length: {result.pattern.length} fixed: {result.pattern.fixed_bytes} "
            f"wildcards: {result.pattern.wildcards}"
        )
        print(f"matches: {result.total_matches} unique: {str(result.unique).lower()}")
        print(f"score: {result.score:.6f}")
        for candidate in payload["candidates"]:
            address = (
                f" cpu={candidate['cpu_address']}" if "cpu_address" in candidate else ""
            )
            print(f"offset={candidate['offset']}{address}")
        if result.total_matches > len(result.offsets):
            print(f"showing: {len(result.offsets)} of {result.total_matches}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
