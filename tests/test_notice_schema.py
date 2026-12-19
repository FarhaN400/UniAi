"""Offline schema regression tests (no database or LLM required)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "Module2"))
from schema import NoticeSchema, ChunkExtractionSchema
from pydantic import ValidationError


class NoticeSchemaTests(unittest.TestCase):
    def test_missing_optional_metadata(self):
        result = NoticeSchema(notice_type="General", title="Notice", key_points=[], summary="Information")
        self.assertIsNone(result.reference_no)
        self.assertIsNone(result.important_dates.last_date)
        self.assertIsNone(result.fees.amount)

    def test_partial_chunk(self):
        result = ChunkExtractionSchema(title=None, notice_type=None, key_points=["A table row"])
        self.assertIsNone(result.title)
        self.assertEqual(result.key_points, ["A table row"])

    def test_complete_notice_requires_core_fields(self):
        with self.assertRaises(ValidationError):
            NoticeSchema(title=None, notice_type=None, key_points=[], summary="Information")

    def test_unknown_category_rejected(self):
        with self.assertRaises(ValidationError):
            ChunkExtractionSchema(notice_type="Unknown")


if __name__ == "__main__":
    unittest.main()
