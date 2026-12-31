"""Lectura y aplicación del formato IPS clásico, sin dependencias externas.

IPS no guarda un checksum del ROM de origen.  El llamador debe verificar el
ROM antes de aplicar el parche.  Los registros que empiezan al final del archivo
extienden la salida con ceros; el parche utilizado en M0 depende de este comportamiento.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


class IpsError(ValueError):
    """El parche está mal formado o es ambiguo para este proyecto."""


@dataclass(frozen=True)
class IpsRecord:
    offset: int
    data: bytes

    @property
    def end(self) -> int:
        return self.offset + len(self.data)


def parse_ips(blob: bytes) -> list[IpsRecord]:
    """Devuelve los registros IPS en orden de aparición.

    Se admiten registros literales y RLE.  No se aceptan bytes después de EOF:
    una extensión opcional de tamaño no es portable y no aparece en el parche
    local.  Los solapamientos se rechazan para no ocultar una escritura ambigua.
    """
    if len(blob) < 8 or blob[:5] != b"PATCH":
        raise IpsError("cabecera IPS ausente (se esperaba PATCH)")

    pos = 5
    records: list[IpsRecord] = []
    while True:
        if pos + 3 > len(blob):
            raise IpsError(f"IPS truncado antes de EOF (byte {pos:#x})")
        marker = blob[pos : pos + 3]
        if marker == b"EOF":
            pos += 3
            if pos != len(blob):
                raise IpsError(
                    f"IPS tiene {len(blob) - pos} bytes inesperados después de EOF"
                )
            break

        offset = int.from_bytes(marker, "big")
        pos += 3
        if pos + 2 > len(blob):
            raise IpsError(f"tamaño de registro truncado en {offset:#x}")
        length = int.from_bytes(blob[pos : pos + 2], "big")
        pos += 2

        if length:
            end = pos + length
            if end > len(blob):
                raise IpsError(f"dato literal truncado en {offset:#x}")
            data = blob[pos:end]
            pos = end
        else:
            if pos + 3 > len(blob):
                raise IpsError(f"registro RLE truncado en {offset:#x}")
            count = int.from_bytes(blob[pos : pos + 2], "big")
            pos += 2
            value = blob[pos]
            pos += 1
            data = bytes([value]) * count

        if data:
            records.append(IpsRecord(offset, data))

    ordered = sorted(records, key=lambda record: record.offset)
    previous: IpsRecord | None = None
    for record in ordered:
        if previous is not None and record.offset < previous.end:
            raise IpsError(
                "registros IPS solapados: "
                f"{previous.offset:#x}..{previous.end:#x} y "
                f"{record.offset:#x}..{record.end:#x}"
            )
        previous = record
    return records


def apply_ips(rom: bytes, records: Iterable[IpsRecord], max_size: int = 32 * 1024 * 1024) -> bytes:
    """Aplica registros a una copia del ROM y devuelve el resultado completo.

    Un registro posterior al EOF del ROM original amplía la salida.  El tamaño
    final es el máximo entre el ROM original y el final de cualquier registro;
    nunca se trunca el original implicitamente.
    """
    records = list(records)
    output = bytearray(rom)
    final_size = len(output)
    for record in records:
        if record.end > max_size:
            raise IpsError(
                f"registro fuera del presupuesto de {max_size} bytes: "
                f"{record.offset:#x}..{record.end:#x}"
            )
        final_size = max(final_size, record.end)

    if final_size > max_size:
        raise IpsError(f"salida supera el presupuesto de {max_size} bytes")
    if final_size > len(output):
        output.extend(b"\x00" * (final_size - len(output)))

    for record in records:
        output[record.offset : record.end] = record.data
    return bytes(output)


def apply_file(rom_path: str | Path, patch_path: str | Path, max_size: int = 32 * 1024 * 1024) -> bytes:
    """Conveniencia para herramientas de línea de comandos."""
    rom = Path(rom_path).read_bytes()
    records = parse_ips(Path(patch_path).read_bytes())
    return apply_ips(rom, records, max_size=max_size)
