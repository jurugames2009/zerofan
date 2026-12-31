"""Tablas binarias versionadas usadas por las herramientas del proyecto.

Cabecera de 16 bytes, todos los enteros little endian:
    magic[4], ver:u16, count:u16, stride:u16, flags:u16, reserved:u32
El payload contiene `count` registros de exactamente `stride` bytes.  Los
scripts deben leer la cabecera en vez de hardcodear el tamaño de fila.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Iterable, Sequence


HEADER = struct.Struct("<4sHHHHI")
HEADER_SIZE = HEADER.size


class TableError(ValueError):
    pass


@dataclass(frozen=True)
class TableHeader:
    magic: bytes
    ver: int
    count: int
    stride: int
    flags: int = 0
    reserved: int = 0

    def pack(self) -> bytes:
        return HEADER.pack(self.magic, self.ver, self.count, self.stride, self.flags, self.reserved)


def make_header(magic: bytes | str, ver: int, count: int, stride: int) -> TableHeader:
    if isinstance(magic, str):
        magic = magic.encode("ascii")
    if len(magic) != 4:
        raise TableError("MAGIC debe tener cuatro bytes")
    if not 0 <= ver <= 0xFFFF or not 0 <= count <= 0xFFFF or not 0 <= stride <= 0xFFFF:
        raise TableError("ver/count/stride fuera del rango u16")
    if stride == 0 and count:
        raise TableError("stride no puede ser cero con registros")
    return TableHeader(magic, ver, count, stride)


def write_table(
    path: str | Path,
    magic: bytes | str,
    ver: int,
    stride: int,
    records: Iterable[bytes],
    record_struct: struct.Struct | None = None,
) -> TableHeader:
    """Escribe una tabla completa y comprueba que cada fila tenga `stride`."""
    rows = list(records)
    if record_struct is not None and record_struct.size != stride:
        raise TableError(f"stride {stride} != tamaño de registro {record_struct.size}")
    for index, row in enumerate(rows):
        if len(row) != stride:
            raise TableError(f"fila {index}: {len(row)} bytes, se esperaban {stride}")
    header = make_header(magic, ver, len(rows), stride)
    Path(path).write_bytes(header.pack() + b"".join(rows))
    return header


def read_table(
    path: str | Path,
    expected_magic: bytes | str | None = None,
    expected_ver: int | None = None,
    expected_stride: int | None = None,
) -> tuple[TableHeader, bytes]:
    """Lee y valida MAGIC/ver/count/stride y la longitud completa del archivo."""
    blob = Path(path).read_bytes()
    if len(blob) < HEADER_SIZE:
        raise TableError("archivo más corto que la cabecera")
    magic, ver, count, stride, flags, reserved = HEADER.unpack_from(blob)
    header = TableHeader(magic, ver, count, stride, flags, reserved)
    if expected_magic is not None:
        expected = expected_magic.encode("ascii") if isinstance(expected_magic, str) else expected_magic
        if magic != expected:
            raise TableError(f"MAGIC inesperado: {magic!r}")
    if expected_ver is not None and ver != expected_ver:
        raise TableError(f"versión inesperada: {ver}")
    if expected_stride is not None and stride != expected_stride:
        raise TableError(f"stride inesperado: {stride}")
    expected_size = HEADER_SIZE + count * stride
    if len(blob) != expected_size:
        raise TableError(f"tamaño {len(blob)} != cabecera+payload {expected_size}")
    return header, blob[HEADER_SIZE:]


def records_from_payload(header: TableHeader, payload: bytes, record_struct: struct.Struct) -> list[tuple]:
    if header.stride != record_struct.size:
        raise TableError(f"stride {header.stride} != tamaño de registro {record_struct.size}")
    if len(payload) != header.count * header.stride:
        raise TableError("payload no coincide con count*stride")
    return [record_struct.unpack_from(payload, index * header.stride) for index in range(header.count)]
