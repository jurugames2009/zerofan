"""Decodificador GIF87a/GIF89a mínimo pero completo para hojas de sprites.

No usa Pillow ni ImageMagick en tiempo de ejecución.  Devuelve frames RGBA ya
compuestos sobre el lienzo lógico; la transparencia se conserva con alpha=0.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


RGBA = tuple[int, int, int, int]
TRANSPARENT: RGBA = (0, 0, 0, 0)


class GifError(ValueError):
    pass


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.position = 0

    def read(self, size: int) -> bytes:
        if size < 0 or self.position + size > len(self.data):
            raise GifError(f"GIF truncado en byte {self.position:#x}")
        result = self.data[self.position : self.position + size]
        self.position += size
        return result

    def u8(self) -> int:
        return self.read(1)[0]

    def u16(self) -> int:
        return int.from_bytes(self.read(2), "little")

    def subblocks(self) -> bytes:
        output = bytearray()
        while True:
            size = self.u8()
            if size == 0:
                return bytes(output)
            output.extend(self.read(size))


def _color_table(reader: _Reader, packed: int) -> list[RGBA]:
    if not packed & 0x80:
        return []
    count = 1 << ((packed & 0x07) + 1)
    raw = reader.read(count * 3)
    return [(raw[i], raw[i + 1], raw[i + 2], 255) for i in range(0, len(raw), 3)]


def _read_code(data: bytes, bit_position: int, size: int) -> int:
    value = 0
    for bit in range(size):
        absolute = bit_position + bit
        if absolute // 8 >= len(data):
            raise GifError("código LZW GIF truncado")
        value |= ((data[absolute // 8] >> (absolute % 8)) & 1) << bit
    return value


def decode_gif_lzw(data: bytes, minimum_code_size: int, expected_pixels: int) -> bytes:
    """Decodifica los códigos LZW de un bloque de imagen GIF."""
    if not 2 <= minimum_code_size <= 8:
        raise GifError(f"tamaño de código LZW inválido: {minimum_code_size}")
    clear = 1 << minimum_code_size
    end = clear + 1
    code_size = minimum_code_size + 1
    dictionary: list[bytes] = []

    def reset() -> None:
        nonlocal dictionary, code_size
        dictionary = [bytes([value]) for value in range(clear)] + [b"", b""]
        code_size = minimum_code_size + 1

    reset()
    output = bytearray()
    bit_position = 0
    previous: bytes | None = None
    while True:
        code = _read_code(data, bit_position, code_size)
        bit_position += code_size
        if code == clear:
            reset()
            previous = None
            continue
        if code == end:
            break
        if previous is None:
            if code >= len(dictionary) or not dictionary[code]:
                raise GifError("código LZW inicial inválido")
            entry = dictionary[code]
            output.extend(entry)
            previous = entry
        else:
            if code < len(dictionary) and dictionary[code]:
                entry = dictionary[code]
            elif code == len(dictionary):
                entry = previous + previous[:1]
            else:
                raise GifError(f"código LZW fuera de diccionario: {code}")
            output.extend(entry)
            dictionary.append(previous + entry[:1])
            if len(dictionary) == (1 << code_size) and code_size < 12:
                code_size += 1
            previous = entry
        if len(output) > expected_pixels:
            raise GifError("LZW GIF produjo más píxeles de los declarados")
        if len(output) == expected_pixels:
            # Todavía hay que consumir el código de fin si está disponible, pero
            # para una imagen ya completa no es necesario para el render.
            return bytes(output)
    if len(output) != expected_pixels:
        raise GifError(f"LZW GIF produjo {len(output)} de {expected_pixels} píxeles")
    return bytes(output)


def _deinterlace(pixels: bytes, width: int, height: int) -> bytes:
    rows: list[int] = []
    for start, step in ((0, 8), (4, 8), (2, 4), (1, 2)):
        rows.extend(range(start, height, step))
    output = bytearray(width * height)
    for source_row, destination_row in enumerate(rows):
        source = source_row * width
        destination = destination_row * width
        output[destination : destination + width] = pixels[source : source + width]
    return bytes(output)


@dataclass
class GifFrame:
    index: int
    width: int
    height: int
    pixels: list[RGBA]
    delay: int
    disposal: int
    left: int
    top: int
    frame_width: int
    frame_height: int

    def pixel(self, x: int, y: int) -> RGBA:
        return self.pixels[y * self.width + x]


@dataclass
class GifDocument:
    width: int
    height: int
    frames: list[GifFrame]
    background: RGBA

    def frame(self, index: int = 0) -> GifFrame:
        if not 0 <= index < len(self.frames):
            raise GifError(f"frame GIF {index} fuera de rango (hay {len(self.frames)})")
        return self.frames[index]


def decode_gif(data: bytes) -> GifDocument:
    reader = _Reader(data)
    if reader.read(6) not in {b"GIF87a", b"GIF89a"}:
        raise GifError("cabecera GIF87a/GIF89a ausente")
    width, height = reader.u16(), reader.u16()
    if width == 0 or height == 0:
        raise GifError("lienzo GIF con dimensiones cero")
    packed = reader.u8()
    background_index = reader.u8()
    reader.u8()  # aspect ratio
    global_palette = _color_table(reader, packed)
    background: RGBA = (
        global_palette[background_index]
        if background_index < len(global_palette)
        else (0, 0, 0, 255)
    )
    canvas: list[RGBA] = [TRANSPARENT] * (width * height)
    frames: list[GifFrame] = []
    pending_packed = 0
    pending_delay = 0
    pending_transparent: int | None = None

    while reader.position < len(data):
        marker = reader.u8()
        if marker == 0x3B:  # trailer
            break
        if marker == 0x21:  # extension
            label = reader.u8()
            if label == 0xF9:  # graphic control extension
                size = reader.u8()
                if size != 4:
                    raise GifError("GCE GIF con tamaño distinto de cuatro")
                block = reader.read(4)
                pending_packed = block[0]
                pending_delay = int.from_bytes(block[1:3], "little")
                pending_transparent = block[3] if pending_packed & 1 else None
                reader.u8()  # terminador de subbloques
            else:
                reader.subblocks()
            continue
        if marker != 0x2C:
            raise GifError(f"bloque GIF desconocido: 0x{marker:02X}")

        left, top = reader.u16(), reader.u16()
        frame_width, frame_height = reader.u16(), reader.u16()
        image_packed = reader.u8()
        if frame_width == 0 or frame_height == 0:
            raise GifError("imagen GIF con dimensiones cero")
        if left + frame_width > width or top + frame_height > height:
            raise GifError("imagen GIF fuera del lienzo lógico")
        local_palette = _color_table(reader, image_packed)
        palette = local_palette or global_palette
        if not palette:
            raise GifError("imagen GIF sin paleta")
        minimum_code_size = reader.u8()
        compressed = reader.subblocks()
        indices = decode_gif_lzw(compressed, minimum_code_size, frame_width * frame_height)
        if image_packed & 0x40:
            indices = _deinterlace(indices, frame_width, frame_height)

        previous_canvas = canvas.copy() if ((pending_packed >> 2) & 7) == 3 else None
        for source_index, palette_index in enumerate(indices):
            if palette_index >= len(palette):
                raise GifError(f"índice de paleta GIF fuera de rango: {palette_index}")
            if palette_index == pending_transparent:
                continue
            color = palette[palette_index]
            source_x = source_index % frame_width
            source_y = source_index // frame_width
            destination = (top + source_y) * width + left + source_x
            canvas[destination] = color

        frames.append(
            GifFrame(
                index=len(frames),
                width=width,
                height=height,
                pixels=canvas.copy(),
                delay=pending_delay,
                disposal=(pending_packed >> 2) & 7,
                left=left,
                top=top,
                frame_width=frame_width,
                frame_height=frame_height,
            )
        )

        disposal = (pending_packed >> 2) & 7
        if disposal == 2:
            for y in range(top, top + frame_height):
                start = y * width + left
                canvas[start : start + frame_width] = [TRANSPARENT] * frame_width
        elif disposal == 3 and previous_canvas is not None:
            canvas = previous_canvas
        pending_packed = 0
        pending_delay = 0
        pending_transparent = None

    if not frames:
        raise GifError("GIF sin imágenes")
    return GifDocument(width, height, frames, background)


def read_gif(path: str | Path) -> GifDocument:
    return decode_gif(Path(path).read_bytes())
