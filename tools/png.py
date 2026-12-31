"""Lector PNG pequeño para assets indexados de 4 bpp, sin Pillow.

Soporta PNG no entrelazados de color type 3 (paleta), bit depth 1/2/4/8,
filtros 0..4 y PLTE/tRNS.  Es deliberadamente limitado: no se usa para
convertir imágenes truecolor ni para afirmar que una imagen es apta para OAM.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import zlib


class PngError(ValueError):
    pass


RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class PngImage:
    width: int
    height: int
    bit_depth: int
    palette: tuple[tuple[int, int, int], ...]
    transparency: bytes
    indices: tuple[tuple[int, ...], ...]

    def rgba(self, x: int, y: int) -> RGBA:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError((x, y))
        index = self.indices[y][x]
        if index >= len(self.palette):
            raise PngError(f"índice PLTE fuera de rango: {index}")
        red, green, blue = self.palette[index]
        alpha = self.transparency[index] if index < len(self.transparency) else 255
        return red, green, blue, alpha


def _paeth(a: int, b: int, c: int) -> int:
    estimate = a + b - c
    da, db, dc = abs(estimate - a), abs(estimate - b), abs(estimate - c)
    if da <= db and da <= dc:
        return a
    if db <= dc:
        return b
    return c


def _unfilter(raw: bytes, width: int, height: int, bit_depth: int) -> list[bytes]:
    stride = (width * bit_depth + 7) // 8
    expected = height * (stride + 1)
    if len(raw) != expected:
        raise PngError(f"IDAT tiene {len(raw)} bytes; se esperaban {expected}")
    rows: list[bytes] = []
    previous = bytearray(stride)
    position = 0
    for _ in range(height):
        filter_type = raw[position]
        position += 1
        current = bytearray(raw[position : position + stride])
        position += stride
        # Para bit depths menores de 8, bpp se redondea a uno según PNG.
        bpp = max(1, (bit_depth + 7) // 8)
        for x in range(stride):
            left = current[x - bpp] if x >= bpp else 0
            up = previous[x]
            upper_left = previous[x - bpp] if x >= bpp else 0
            if filter_type == 0:
                predictor = 0
            elif filter_type == 1:
                predictor = left
            elif filter_type == 2:
                predictor = up
            elif filter_type == 3:
                predictor = (left + up) // 2
            elif filter_type == 4:
                predictor = _paeth(left, up, upper_left)
            else:
                raise PngError(f"filtro PNG inválido: {filter_type}")
            current[x] = (current[x] + predictor) & 0xFF
        rows.append(bytes(current))
        previous = current
    return rows


def _unpack_row(row: bytes, width: int, bit_depth: int) -> tuple[int, ...]:
    if bit_depth == 8:
        if len(row) < width:
            raise PngError("fila PNG de 8 bpp truncada")
        return tuple(row[:width])
    mask = (1 << bit_depth) - 1
    result: list[int] = []
    for byte in row:
        for shift in range(8 - bit_depth, -1, -bit_depth):
            result.append((byte >> shift) & mask)
            if len(result) == width:
                return tuple(result)
    if len(result) != width:
        raise PngError("fila PNG indexada truncada")
    return tuple(result)


def decode_png(data: bytes) -> PngImage:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise PngError("firma PNG ausente")
    position = 8
    header: tuple[int, ...] | None = None
    palette: list[tuple[int, int, int]] = []
    transparency = b""
    compressed = bytearray()
    while position < len(data):
        if position + 12 > len(data):
            raise PngError("chunk PNG truncado")
        length = int.from_bytes(data[position : position + 4], "big")
        kind = data[position + 4 : position + 8]
        end = position + 12 + length
        if end > len(data):
            raise PngError("chunk PNG fuera del archivo")
        payload = data[position + 8 : position + 8 + length]
        position = end
        if kind == b"IHDR":
            if length != 13 or header is not None:
                raise PngError("IHDR inválido o duplicado")
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"PLTE":
            if length == 0 or length % 3 or length > 768:
                raise PngError("PLTE inválido")
            palette = [tuple(payload[i : i + 3]) for i in range(0, length, 3)]
        elif kind == b"tRNS":
            transparency = payload
        elif kind == b"IDAT":
            compressed.extend(payload)
        elif kind == b"IEND":
            break
    if header is None:
        raise PngError("IHDR ausente")
    width, height, bit_depth, color_type, compression, filtering, interlace = header
    if width == 0 or height == 0:
        raise PngError("dimensiones PNG cero")
    if color_type != 3 or bit_depth not in {1, 2, 4, 8}:
        raise PngError("sólo se admiten PNG indexados de 1/2/4/8 bpp")
    if compression != 0 or filtering != 0 or interlace != 0:
        raise PngError("PNG comprimido/entrelazado no admitido")
    if not palette or len(palette) > (1 << bit_depth):
        raise PngError("PLTE no coincide con el bit depth")
    try:
        raw = zlib.decompress(bytes(compressed))
    except zlib.error as exc:
        raise PngError("IDAT zlib inválido") from exc
    rows = _unfilter(raw, width, height, bit_depth)
    indices = tuple(_unpack_row(row, width, bit_depth) for row in rows)
    return PngImage(width, height, bit_depth, tuple(palette), transparency, indices)


def read_png(path: str | Path) -> PngImage:
    return decode_png(Path(path).read_bytes())


def pack_gba_4bpp_row(row: tuple[int, ...] | list[int]) -> bytes:
    """Empaqueta una fila de 8 píxeles: izquierda=low nibble, derecha=high."""
    if len(row) != 8 or any(not 0 <= value <= 15 for value in row):
        raise PngError("una fila GBA 4bpp debe tener ocho índices de 0..15")
    return bytes((row[x + 1] << 4) | row[x] for x in range(0, 8, 2))


def pack_gba_4bpp_tiles(image: PngImage) -> bytes:
    """Convierte una hoja indexada en tiles 8x8 row-major, sin recortar."""
    if image.bit_depth != 4:
        raise PngError("la hoja debe tener bit depth 4")
    if image.width % 8 or image.height % 8:
        raise PngError("la hoja debe tener dimensiones múltiples de ocho")
    output = bytearray()
    for tile_y in range(0, image.height, 8):
        for tile_x in range(0, image.width, 8):
            for y in range(8):
                row = image.indices[tile_y + y][tile_x : tile_x + 8]
                output.extend(pack_gba_4bpp_row(row))
    return bytes(output)


def rgb555(color: tuple[int, int, int]) -> int:
    red, green, blue = color
    if any(not 0 <= value <= 255 for value in color):
        raise PngError("color RGB fuera de rango")
    return (red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10)


def palette_gba_bytes(image: PngImage, count: int = 16) -> bytes:
    if count < 0 or count > len(image.palette):
        raise PngError("paleta PNG insuficiente")
    return b"".join(rgb555(color).to_bytes(2, "little") for color in image.palette[:count])


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    )


def encode_rgba_png(width: int, height: int, pixels: list[RGBA] | bytes) -> bytes:
    """Codifica un lienzo RGBA8 no entrelazado, útil para revisiones locales."""
    if width <= 0 or height <= 0 or len(pixels) != width * height:
        raise PngError("lienzo RGBA con dimensiones o longitud incorrectas")
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filtro None
        start = y * width
        for red, green, blue, alpha in pixels[start : start + width]:
            if any(not 0 <= value <= 255 for value in (red, green, blue, alpha)):
                raise PngError("píxel RGBA fuera de rango")
            rows.extend((red, green, blue, alpha))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
        + _png_chunk(b"IEND", b"")
    )


def write_rgba_png(path: str | Path, width: int, height: int, pixels: list[RGBA] | bytes) -> None:
    Path(path).write_bytes(encode_rgba_png(width, height, pixels))
