#!/usr/bin/env python3
"""Verifica los inputs y reconstruye el ROM base de M0.

El CRC y SHA-1 del ROM limpio son obligatorios: IPS no contiene información
para detectar una base incorrecta.  El SHA-1 del parche y el SHA-1 del resultado
se leen de archivos versionados para que una reconstrucción accidental falle.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys
import zlib

try:  # Funciona tanto como script como módulo de pruebas.
    from .ips import IpsError, apply_ips, parse_ips
except ImportError:  # pragma: no cover - ruta usada por `python tools/...`
    from ips import IpsError, apply_ips, parse_ips


CLEAN_CRC32 = 0x2784F3F2
CLEAN_SHA1 = "403a78f2cad93d41e4b0f2e520ce08026531664b"
MAX_ROM_SIZE = 32 * 1024 * 1024


class VerificationError(RuntimeError):
    pass


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def read_hash_file(path: Path) -> str:
    """Lee el primer hash de un archivo compatible con `sha1sum`."""
    if not path.is_file():
        raise VerificationError(f"falta el archivo de hash: {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        candidate = line.split()[0].lower()
        if len(candidate) == 40 and all(c in "0123456789abcdef" for c in candidate):
            return candidate
        raise VerificationError(f"hash inválido en {path}: {line!r}")
    raise VerificationError(f"archivo de hash vacío: {path}")


def default_rom() -> Path:
    candidates = [
        Path("rom/in/base.gba"),
        Path("rom/Mega Man Zero 3 (USA).gba"),
        Path("Mega Man Zero 3 (USA).gba"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[-1]


def default_patch() -> Path:
    """Prefiere la entrada oficial cuando el usuario la haya colocado.

    El hash esperado sigue siendo obligatorio: si `rom/in/mmz3ex.ips` es otra
    versión, el build se detiene en vez de mezclarla silenciosamente con M0.
    """
    candidates = [
        Path("rom/in/mmz3ex.ips"),
        Path("rom/in/z3-ex.ips"),
        Path("z3-ex.ips"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[-1]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=default_rom(), help="ROM USA limpio")
    parser.add_argument("--patch", type=Path, default=default_patch(), help="parche EX IPS")
    parser.add_argument("--base-sha1", type=Path, default=Path("base.sha1"))
    parser.add_argument("--patch-sha1", type=Path, default=Path("patch.sha1"))
    parser.add_argument("--output", type=Path, default=Path("rom/base-ex.gba"))
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="verifica y reconstruye en memoria, sin escribir el ROM de salida",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        clean = args.rom.read_bytes()
        patch = args.patch.read_bytes()
    except OSError as exc:
        raise VerificationError(str(exc)) from exc

    clean_sha = sha1(clean)
    clean_crc = crc32(clean)
    if clean_crc != CLEAN_CRC32 or clean_sha != CLEAN_SHA1:
        raise VerificationError(
            "ROM limpio no canónico; no se aplica el parche. "
            f"Esperado CRC32={CLEAN_CRC32:08X} SHA1={CLEAN_SHA1}; "
            f"obtenido CRC32={clean_crc:08X} SHA1={clean_sha}"
        )

    expected_patch_sha = read_hash_file(args.patch_sha1)
    patch_sha = sha1(patch)
    if patch_sha != expected_patch_sha:
        raise VerificationError(
            f"parche diferente al congelado: esperado {expected_patch_sha}, obtenido {patch_sha}"
        )

    records = parse_ips(patch)
    patched = apply_ips(clean, records, max_size=MAX_ROM_SIZE)
    expected_base_sha = read_hash_file(args.base_sha1)
    actual_base_sha = sha1(patched)
    if actual_base_sha != expected_base_sha:
        raise VerificationError(
            "la reconstrucción no coincide con base.sha1; no se escribe salida. "
            f"Esperado {expected_base_sha}, obtenido {actual_base_sha}"
        )

    if not args.no_write:
        if args.output.resolve() in {args.rom.resolve(), args.patch.resolve()}:
            raise VerificationError("la salida no puede sobrescribir un input")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + f".tmp-{os.getpid()}")
        try:
            temporary.write_bytes(patched)
            if sha1(temporary.read_bytes()) != expected_base_sha:
                raise VerificationError("el archivo escrito no coincide con el hash verificado")
            os.replace(temporary, args.output)
        finally:
            if temporary.exists():
                temporary.unlink()

    print(f"clean: sha1={clean_sha} crc32={clean_crc:08X} bytes={len(clean)}")
    print(f"patch: sha1={patch_sha} records={len(records)} bytes={len(patch)}")
    print(
        f"base: sha1={actual_base_sha} crc32={crc32(patched):08X} "
        f"bytes={len(patched)}"
    )
    if not args.no_write:
        print(f"wrote: {args.output}")
    print("M0 reproduccible: OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (VerificationError, IpsError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
