import struct
import tempfile
import unittest
from pathlib import Path

from tools.lz77 import Lz77Error, compress_lz77, decompress_lz77
from tools.tbl import TableError, make_header, read_table, records_from_payload, write_table


class TableTests(unittest.TestCase):
    def test_header_roundtrip_and_records(self):
        record = struct.Struct("<HH")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.bin"
            header = write_table(path, "TEST", 1, record.size, [record.pack(1, 2), record.pack(3, 4)])
            self.assertEqual((header.magic, header.ver, header.count, header.stride), (b"TEST", 1, 2, 4))
            loaded, payload = read_table(path, "TEST", 1, 4)
            self.assertEqual(records_from_payload(loaded, payload, record), [(1, 2), (3, 4)])

    def test_bad_length_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.bin"
            path.write_bytes(make_header("TEST", 1, 1, 2).pack() + b"x")
            with self.assertRaises(TableError):
                read_table(path)


class Lz77Tests(unittest.TestCase):
    def test_empty_and_literal_data(self):
        for data in [b"", b"a", b"abcdefgh", bytes(range(32))]:
            with self.subTest(data=data):
                self.assertEqual(decompress_lz77(compress_lz77(data)), data)

    def test_repeated_data_uses_backreferences(self):
        data = b"abcabcabcabc" * 20 + bytes(range(256)) * 3
        compressed = compress_lz77(data)
        self.assertLess(len(compressed), len(data) + 4)
        self.assertEqual(decompress_lz77(compressed), data)

    def test_truncated_and_bad_displacement(self):
        with self.assertRaises(Lz77Error):
            decompress_lz77(b"\x10\x03\x00\x00\x80")
        # Un literal seguido de una referencia imposible.
        with self.assertRaises(Lz77Error):
            decompress_lz77(b"\x10\x04\x00\x00\x40A\x00\x01")


if __name__ == "__main__":
    unittest.main()
