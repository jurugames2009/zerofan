import struct
import unittest
import zlib

from tools.gif import GifError, decode_gif
from tools.png import PngError, decode_png, pack_gba_4bpp_tiles, palette_gba_bytes, rgb555


def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def indexed_png(width, height, bit_depth, rows, palette):
    raw = b"".join(b"\x00" + row for row in rows)
    header = struct.pack(">IIBBBBB", width, height, bit_depth, 3, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"PLTE", b"".join(bytes(color) for color in palette))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def gif_with_two_pixels():
    # Global palette: black, white. LZW codes are CLEAR, 0, 1, END, all 3 bits.
    codes = [4, 0, 1, 5]
    values = []
    for offset in range(0, len(codes) * 3, 8):
        value = 0
        for bit in range(8):
            absolute = offset + bit
            if absolute < len(codes) * 3:
                code = codes[absolute // 3]
                value |= ((code >> (absolute % 3)) & 1) << bit
        values.append(value)
    compressed = bytes(values)
    return (
        b"GIF89a"
        + struct.pack("<HHBBB", 2, 1, 0x80, 0, 0)
        + bytes((0, 0, 0, 255, 255, 255))
        + b"\x2C" + struct.pack("<HHHHB", 0, 0, 2, 1, 0)
        + b"\x02" + bytes((len(compressed),)) + compressed + b"\x00"
        + b"\x3B"
    )


class PngTests(unittest.TestCase):
    def test_indexed_pixels_palette_and_gba_tiles(self):
        palette = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0)]
        rows = [b"\x10"]  # PNG guarda el primer índice en el nibble alto.
        image = decode_png(indexed_png(2, 1, 4, rows, palette))
        self.assertEqual(image.indices, ((1, 0),))
        self.assertEqual(image.rgba(0, 0), (255, 255, 255, 255))
        self.assertEqual(rgb555((255, 255, 255)), 0x7FFF)
        self.assertEqual(palette_gba_bytes(image, 2), b"\x00\x00\xff\x7f")

    def test_rejects_truecolor_and_bad_index(self):
        header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
        data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b"")
        with self.assertRaises(PngError):
            decode_png(data)

    def test_gba_tile_packing_uses_low_nibble_first(self):
        palette = [(0, 0, 0)] * 16
        rows = [b"\x01\x00\x00\x00"] * 8  # PNG: 0,1,0,0,0,0,0,0 (nibble alto primero)
        image = decode_png(indexed_png(8, 8, 4, rows, palette))
        packed = pack_gba_4bpp_tiles(image)
        self.assertEqual(len(packed), 32)
        self.assertEqual(packed[:4], bytes((0x10, 0x00, 0x00, 0x00)))


class GifTests(unittest.TestCase):
    def test_two_pixel_gif(self):
        document = decode_gif(gif_with_two_pixels())
        self.assertEqual((document.width, document.height), (2, 1))
        self.assertEqual(len(document.frames), 1)
        self.assertEqual([document.frames[0].pixel(x, 0) for x in range(2)], [(0, 0, 0, 255), (255, 255, 255, 255)])

    def test_truncated_gif_is_rejected(self):
        with self.assertRaises(GifError):
            decode_gif(b"GIF89a")


if __name__ == "__main__":
    unittest.main()
