"""Offline integration tests of the real parser, router and retrieval functions.

Synthetic notices only; providers are replaced at import time. No API keys,
database reads, LLM calls or official deadline claims.
"""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

from Module4.conversation_state import ConversationState
from Module4.evidence import validate_claims
from test_academic_scope import import_retrieve_offline, notice

BACKEND = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, BACKEND / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AccuracyRoutingTests(unittest.TestCase):
    def setUp(self):
        self.first = notice("first", "Registration Notice", "05-10-2026")
        self.first["structured_data"]["reference_no"] = "TEST/FIRST"
        self.second = notice("second", "Registration Notice", "06-10-2026")
        self.second["structured_data"]["reference_no"] = "TEST/SECOND"
        self.second["structured_data"]["important_dates"] = {"last_date": "15-10-2026"}
        self.rows = [self.first, self.second]
        self.retrieval = import_retrieve_offline(self.rows)
        groq = types.ModuleType("langchain_groq")
        groq.ChatGroq = Mock()
        messages = types.ModuleType("langchain_core.messages")
        messages.SystemMessage = messages.HumanMessage = Mock()
        prompt = types.ModuleType("Module4.prompt")
        # A chain that fails if an unmocked external inference path is reached.
        class FakePrompt:
            def __or__(self, model):
                return types.SimpleNamespace(invoke=Mock(side_effect=AssertionError("No live inference")))
        prompt.rag_prompt = FakePrompt()
        modules = {
            "langchain_groq": groq, "langchain_core.messages": messages,
            "Module4.prompt": prompt, "retrieve": self.retrieval,
        }
        missing = object()
        names = [*modules, "Module4.query_understanding"]
        previous = {name: sys.modules.get(name, missing) for name in names}
        def restore_modules():
            for name, value in previous.items():
                if value is missing:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = value
        self.addCleanup(restore_modules)
        sys.modules.update(modules)
        self.parser = load_module("Module4._test_accuracy_parser", "Module4/query_understanding.py")
        sys.modules["Module4.query_understanding"] = self.parser
        self.main = load_module("Module4._test_accuracy_main", "Module4/main.py")
        self.state = ConversationState()

    def ask(self, question):
        return self.main.ask_uniai(question, self.state)

    def test_ordinal_fact_uses_selected_notice_and_preserves_list(self):
        self.state.append_turn("List notices", "List", records=self.rows)
        answer = self.ask("What is the reference number of the second notice?")
        self.assertIn("TEST/SECOND", answer)
        self.assertNotIn("TEST/FIRST", answer)
        self.assertEqual(self.state.get_last_notice_records(), self.rows)
        self.assertEqual(self.state.get_last_answer_records(), [self.second])
        answer = self.ask("What is the deadline of the second notice?")
        self.assertIn("15-10-2026", answer)
        self.assertEqual(self.state.get_last_notice_records(), self.rows)

    def test_dated_fact_question_does_not_list_notices(self):
        answer = self.ask("What is the reference number of the notice dated 5 October 2026?")
        self.assertIn("Reference number: TEST/FIRST", answer)
        self.assertEqual(self.state.get_last_answer_records(), [self.first])

    def test_dated_notice_with_multiple_matches_requests_clarification(self):
        other = notice("third", "Different registration notice", "05-10-2026")
        self.rows.append(other)
        answer = self.ask("What is the reference number of the notice dated 5 October 2026?")
        self.assertIn("Which notice do you mean?", answer)
        self.assertEqual(len(self.state.get_last_answer_records()), 2)

    def test_ordinal_day_is_not_a_list_item(self):
        parsed = self.parser.fallback_understand_query(
            "What is the reference number of the notice dated 5th October 2026?", self.state)
        self.assertNotEqual(parsed.intent, "ordinal_followup")
        self.assertIn("TEST/FIRST", self.ask(
            "What is the reference number of the notice dated 5th October 2026?"))

    def test_latest_fact_is_answered_not_listed(self):
        self.state.set_active_notice(self.first)
        answer = self.ask("What is the reference number of the latest notice?")
        self.assertIn("Reference number: TEST/SECOND", answer)
        self.assertEqual(self.state.get_last_answer_records(), [self.second])

    def test_new_unrecognised_topic_does_not_reuse_active_document(self):
        self.state.set_active_notice(self.first)
        with patch.object(self.main, "retrieve_context", return_value=[]) as search:
            answer = self.ask("What is the migration fee?")
        search.assert_called_once()
        self.assertNotIn(self.first["url"], answer)
        self.assertIsNone(self.state.get_active_notice())

    def test_short_contextual_followup_still_works(self):
        self.state.set_active_notice(self.second)
        answer = self.ask("What is its deadline?")
        self.assertIn("15-10-2026", answer)

    def test_multi_notice_followup_reuses_prior_evidence_not_search(self):
        self.state.append_turn("List notices", "List", records=self.rows)
        with patch.object(self.main, "_safe_grounded_answer", return_value="Compared") as rag:
            self.assertEqual(self.ask("Compare both notices' deadlines"), "Compared")
        self.assertEqual(rag.call_args.args[1], self.rows)

    def test_plural_fact_not_list_and_explicit_list_still_works(self):
        for question in ("What are the deadlines in these notices?", "Show the fees in these notices"):
            parsed = self.parser.fallback_understand_query(question)
            self.assertFalse(self.main._is_list_request(question, parsed))
        question = "List notices about scholarship fees"
        self.assertTrue(self.main._is_list_request(question, self.parser.fallback_understand_query(question)))

    def test_ambiguous_deadline_must_not_pick_first_notice(self):
        answer = self.ask("What is the registration deadline?")
        self.assertIn("multiple potentially relevant notices", answer)
        self.assertCountEqual(self.state.get_last_answer_records(), self.rows)

    def test_requested_field_takes_precedence_over_incidental_field_words(self):
        field = self.parser._extract_requested_field
        self.assertEqual(field("What is the official source of the fee notice?"), "source")
        self.assertEqual(field("What is the deadline and official source?"), "deadline")
        self.assertEqual(field("What documents are required for fee reimbursement?"), "documents")

    def test_scope_guard_rejects_wrong_issue_date_and_round(self):
        self.assertEqual(self.retrieval.enforce_source_scope(
            "Notice dated 5 October 2026", self.rows), [self.first])
        first = notice("round1", "WBJEE 2026 First Round Admission")
        second = notice("round2", "WBJEE 2026 Second Round Admission")
        self.assertEqual(self.retrieval.enforce_source_scope(
            "WBJEE 2026 second round admission", [first, second]), [second])


class EvidenceDateTests(unittest.TestCase):
    def test_recombined_date_is_rejected_and_matching_date_is_accepted(self):
        records = {"test": notice("test", "Synthetic test")}
        evidence = {"N1-E1": {"notice_id": "test", "text":
                    "Registration opens on 5 October 2026 and closes on 12 November 2026."}}
        def valid(statement):
            return validate_claims([{"text": statement, "notice_ids": ["test"],
                                     "evidence_refs": ["N1-E1"]}], evidence, records)
        self.assertFalse(valid("Registration closes on 5 November 2026."))
        self.assertTrue(valid("Registration closes on 12 November 2026."))
        self.assertTrue(valid("Registration closes on 12-11-2026."))


if __name__ == "__main__":
    unittest.main()
