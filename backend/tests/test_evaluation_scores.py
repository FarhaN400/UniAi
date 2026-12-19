"""Metrics distinguish successful HTTP requests from verified answer quality."""
import unittest
from evaluation.score_results import summarize


class MetricsTests(unittest.TestCase):
    def test_unreviewed_answers_do_not_count_as_correct(self):
        rows = [
            {"id": "1", "status": "200", "latency_seconds": "2",
             "manual_verdict": "pass", "sources": '[{"url":"a"},{"url":"b"}]',
             "supported_citations": "1", "checkable_claims": "3", "supported_claims": "2"},
            {"id": "2", "status": "200", "latency_seconds": "4",
             "manual_verdict": "not_reviewed", "sources": "[]"},
            {"id": "3", "status": "HTTP_500"},
        ]
        result = summarize(rows)
        self.assertEqual(result["http_success"]["rate"], .6667)
        self.assertEqual(result["manual_review_coverage"]["rate"], .5)
        self.assertEqual(result["manual_answer_pass_rate"]["denominator"], 1)
        self.assertEqual(result["citation_precision"]["rate"], .5)
        self.assertEqual(result["claim_factuality"]["rate"], .6667)
        self.assertEqual(result["latency_seconds"]["p95"], 4)

    def test_no_review_means_no_quality_score(self):
        result = summarize([{"id": "1", "status": "200", "latency_seconds": "1"}])
        self.assertIsNone(result["manual_answer_pass_rate"]["rate"])
        self.assertIsNone(result["citation_precision"]["rate"])
        self.assertIsNone(result["claim_factuality"]["rate"])

    def test_impossible_citation_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid supported_citations"):
            summarize([{"id": "1", "status": "200", "latency_seconds": "1",
                        "sources": "[]", "supported_citations": "1"}])


if __name__ == "__main__":
    unittest.main()
