import unittest

from tools.sigscan import PatternError, find_matches, parse_pattern, scan


class SigscanTests(unittest.TestCase):
    def test_exact_and_full_wildcards(self):
        data = b"\xAA\xBB\xCC\xAA\xBB\xDD\xAA\xBB\xCC"
        self.assertEqual(find_matches(data, "AA BB ??"), [0, 3, 6])
        self.assertEqual(find_matches(data, parse_pattern("AA BB CC")), [0, 6])

    def test_nibble_wildcards(self):
        data = b"\xA0\xAF\xB0\xBF"
        self.assertEqual(find_matches(data, "A?"), [0, 1])
        self.assertEqual(find_matches(data, "?F"), [1, 3])

    def test_compact_pattern_and_comments(self):
        pattern = parse_pattern("# firma\nAABB??CC # comentario")
        self.assertEqual(str(pattern), "AA BB ?? CC")

    def test_scan_score_and_total_with_limit(self):
        data = b"abcabc"
        result = scan(data, "61 62 63", max_results=1)
        self.assertEqual(result.offsets, (0,))
        self.assertEqual(result.total_matches, 2)
        self.assertFalse(result.unique)
        self.assertAlmostEqual(result.score, 50.0)
        unique = scan(b"abc", "61 62 63")
        self.assertTrue(unique.unique)
        self.assertEqual(unique.score, 100.0)

    def test_invalid_patterns(self):
        for text in ["", "A", "GG", "A?B"]:
            with self.subTest(text=text), self.assertRaises(PatternError):
                parse_pattern(text)

    def test_range_is_respected(self):
        data = b"xxabcxxabc"
        self.assertEqual(find_matches(data, "61 62 63", start=3, end=10), [7])
        self.assertEqual(find_matches(data, "61 62 63", start=3, end=9), [])


if __name__ == "__main__":
    unittest.main()
