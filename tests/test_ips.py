import unittest

from tools.ips import IpsError, IpsRecord, apply_ips, parse_ips


def literal_patch(records):
    blob = bytearray(b"PATCH")
    for offset, data in records:
        blob.extend(offset.to_bytes(3, "big"))
        blob.extend(len(data).to_bytes(2, "big"))
        blob.extend(data)
    blob.extend(b"EOF")
    return bytes(blob)


class IpsTests(unittest.TestCase):
    def test_literal_and_rle_records(self):
        rle = (
            b"PATCH"
            + (2).to_bytes(3, "big")
            + b"\x00\x00"
            + (3).to_bytes(2, "big")
            + b"x"
            + b"EOF"
        )
        self.assertEqual(parse_ips(rle), [IpsRecord(2, b"xxx")])
        literal = literal_patch([(4, b"abc"), (8, b"z")])
        self.assertEqual(
            parse_ips(literal), [IpsRecord(4, b"abc"), IpsRecord(8, b"z")]
        )

    def test_extension_zero_fills_and_does_not_truncate(self):
        result = apply_ips(b"abcdef", [IpsRecord(8, b"xy")])
        self.assertEqual(result, b"abcdef\x00\x00xy")
        self.assertEqual(apply_ips(b"abcdef", []), b"abcdef")

    def test_generator_is_consumed_once(self):
        records = (IpsRecord(offset, data) for offset, data in [(1, b"B"), (5, b"C")])
        self.assertEqual(apply_ips(b"abcde", records), b"aBcdeC")

    def test_overlap_and_trailing_data_are_rejected(self):
        with self.assertRaises(IpsError):
            parse_ips(literal_patch([(1, b"abc"), (2, b"z")]))
        with self.assertRaises(IpsError):
            parse_ips(literal_patch([]) + b"extra")

    def test_max_size_is_enforced(self):
        with self.assertRaises(IpsError):
            apply_ips(b"abc", [IpsRecord(20, b"x")], max_size=10)


if __name__ == "__main__":
    unittest.main()
