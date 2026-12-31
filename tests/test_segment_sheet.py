import json
import tempfile
import unittest
from pathlib import Path

from tools.gif import GifDocument, GifFrame
from tools.segment_sheet import (
    color_histogram,
    find_alpha_components,
    validate_histogram,
    apply_review,
)
from tools.png import encode_rgba_png


def document(rows):
    height = len(rows)
    width = len(rows[0])
    pixels = [pixel for row in rows for pixel in row]
    frame = GifFrame(0, width, height, pixels, 0, 0, 0, 0, width, height)
    return GifDocument(width, height, [frame], (0, 0, 0, 0))


TRANSPARENT = (0, 0, 0, 0)
WHITE = (255, 255, 255, 255)


class SegmentSheetTests(unittest.TestCase):
    def test_alpha_components_use_eight_connectivity_and_filter_noise(self):
        doc = document([
            [WHITE, TRANSPARENT, TRANSPARENT, WHITE],
            [TRANSPARENT, WHITE, TRANSPARENT, TRANSPARENT],
            [TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT],
        ])
        candidates, removed, raw_count = find_alpha_components(doc, min_area=2, merge_distance=0)
        self.assertEqual(raw_count, 2)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].area, 2)
        self.assertEqual(candidates[0].bbox, (0, 0, 1, 1))
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["area"], 1)

    def test_raw_ids_survive_noise_filter_and_candidate_ids_are_stable(self):
        doc = document([
            [WHITE, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT],
            [TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT],
            [TRANSPARENT, WHITE, TRANSPARENT, WHITE, TRANSPARENT],
            [TRANSPARENT, WHITE, TRANSPARENT, WHITE, TRANSPARENT],
        ])
        candidates, removed, _ = find_alpha_components(doc, min_area=2, merge_distance=1)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].source_ids, [1, 2])
        self.assertEqual([item["raw_id"] for item in removed], [0])

    def test_row_column_layout_is_order_only_and_categories_stay_unclassified(self):
        doc = document([
            [WHITE, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT],
            [TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT, TRANSPARENT],
            [TRANSPARENT, TRANSPARENT, WHITE, TRANSPARENT, WHITE, TRANSPARENT, TRANSPARENT],
        ])
        candidates, _, raw_count = find_alpha_components(doc, min_area=1, merge_distance=0)
        self.assertEqual(raw_count, 3)
        self.assertEqual([candidate.source_ids for candidate in candidates], [[0], [1], [2]])
        self.assertEqual([(candidate.row, candidate.column) for candidate in candidates], [(0, 0), (1, 0), (1, 1)])
        self.assertTrue(all(candidate.category == "sin_clasificar" for candidate in candidates))

    def test_histogram_rejects_partial_alpha_and_too_many_colors(self):
        doc = document([[ (1, 2, 3, 128), (4, 5, 6, 255) ]])
        report = color_histogram(doc)
        self.assertEqual(report["partial_alpha_pixels"], 1)
        self.assertTrue(validate_histogram(report))
        many = document([[(i, 0, 0, 255) for i in range(17)]])
        self.assertTrue(any("más de 16" in problem for problem in validate_histogram(color_histogram(many))))

    def test_review_override_is_explicit_and_bounded(self):
        doc = document([[WHITE, WHITE], [WHITE, TRANSPARENT]])
        candidates, _, _ = find_alpha_components(doc, min_area=1, merge_distance=0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.json"
            path.write_text(json.dumps({"overrides": {"0": {"category": "orbe", "bbox": [0, 0, 1, 1]}}}))
            apply_review(candidates, path, doc.width, doc.height)
            self.assertEqual(candidates[0].category, "orbe")
            self.assertEqual(candidates[0].display_bbox, (0, 0, 1, 1))
            path.write_text(json.dumps({"overrides": {"0": {"bbox": [0, 0, 99, 99]}}}))
            with self.assertRaises(ValueError):
                apply_review(candidates, path, doc.width, doc.height)

    def test_rgba_png_writer_emits_a_complete_png(self):
        data = encode_rgba_png(1, 1, [WHITE])
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"))
        self.assertIn(b"IDAT", data)


if __name__ == "__main__":
    unittest.main()
