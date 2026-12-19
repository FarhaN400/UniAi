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
from Module4.evidence import validate_claims, sources_from_records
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

    def scheme_notice(self):
        record = notice(
            "scheme", "Dissemination of information regarding the Bhagini Nivedita Uchchashiksha Britti Scheme",
            "17-12-2026",
            summary="Financial assistance to eligible unmarried girl students pursuing undergraduate programmes.",
        )
        record["url"] = "https://makautwb.ac.in/datas/users/0-notice-bhagininivedita26.pdf"
        record["structured_data"]["reference_no"] = "MAKAUT/REG-54/2026/979"
        record["raw_text"] = "Detailed guidelines of the scheme are enclosed herewith."
        return record

    def test_student_seventh_semester_followup_uses_selected_scheme(self):
        scheme = self.scheme_notice()
        self.state.append_turn("Tell me about this scheme", "Scheme overview", records=[scheme])
        answer = self.ask("My friend is in seventh semester. Is she applicable or not?")
        self.assertIn("semester 7 alone", answer)
        self.assertIn("disbursement milestones", answer)
        self.assertIn("nodal officer", answer)
        self.assertIn("jrc.ac.in", answer)
        self.assertEqual(self.state.get_active_notice(), scheme)
        sources = sources_from_records(self.state.get_last_answer_records())
        self.assertEqual(sources[0]["url"], scheme["url"])
        self.assertEqual(sources[1]["source_type"], "reviewed_guideline")
        from evaluation.run_50 import valid_sources
        self.assertTrue(valid_sources(sources))
        self.assertFalse(valid_sources([{"url": "https://www.jrc.ac.in/unreviewed.pdf",
                                        "source_type": "reviewed_guideline"}]))

    def test_profile_only_followup_preserves_previous_scheme(self):
        scheme = self.scheme_notice()
        self.state.set_active_notice(scheme)
        answer = self.ask("She is in seventh semester")
        self.assertIn("semester 7 alone", answer)
        self.assertEqual(self.state.get_active_notice(), scheme)

    def test_course_profile_after_for_does_not_switch_selected_policy(self):
        scheme = self.scheme_notice()
        self.state.set_active_notice(scheme)
        result = self.ask("Is it applicable for B.Tech 7th semester students?")
        self.assertIn("semester 7 alone", result)
        self.assertEqual(self.state.get_active_notice(), scheme)

    def test_extracted_summary_cannot_create_definitive_rejection(self):
        record = notice("policy", "Scholarship Notice", summary="Only students in first semester are eligible.")
        record["raw_text"] = "See separate detailed guidelines."
        self.state.set_active_notice(record)
        result = self.ask("She is in 7th semester. Is she eligible?")
        self.assertNotIn("does not meet the explicitly stated semester condition", result)

    def test_standalone_named_scheme_not_treated_as_exam_search(self):
        scheme = self.scheme_notice()
        self.rows.extend([scheme, notice("exam", "7th Semester Examination Notice"),
                          notice("other", "Other Scholarship Notice")])
        answer = self.ask("Is my friend in 7th semester eligible for Bhagini Nivedita Uchchashiksha Britti?")
        self.assertIn("semester 7 alone", answer)
        self.assertEqual(self.state.get_active_notice(), scheme)

    def test_unmarried_girl_lookup_finds_scheme_title(self):
        scheme = self.scheme_notice()
        self.rows.extend([scheme, notice("other", "Other Scholarship Notice")])
        matched = self.retrieval.retrieve_filtered_notices("Recent scheme for unmarried girls")
        self.assertEqual([r["notice_id"] for r in matched], ["scheme"])

    def test_no_target_and_no_context_asks_for_scheme(self):
        answer = self.ask("My friend is in 7th semester. Is she eligible?")
        self.assertIn("Which notice or scheme", answer)
        self.assertFalse(self.state.get_last_answer_records())

    def test_explicit_new_entrance_exam_overrides_previous_scheme(self):
        scheme = self.scheme_notice()
        admission = notice("wbjee", "WBJEE 2026 Admission Notice")
        admission["raw_text"] = "Only students in first semester are eligible."
        self.rows.append(admission)
        self.state.set_active_notice(scheme)
        answer = self.ask("Is she in 7th semester eligible for WBJEE 2026 admission?")
        self.assertIn("does not meet", answer)
        self.assertNotIn("jrc.ac.in", answer)
        self.assertEqual(self.state.get_active_notice(), admission)

    def test_matching_semester_is_not_overall_eligibility(self):
        record = notice("policy", "Training Programme Notice")
        record["raw_text"] = "Only students in seventh semester are eligible."
        self.state.set_active_notice(record)
        answer = self.ask("My friend is in 7th semester. Can she apply?")
        self.assertIn("meets the explicitly stated semester condition", answer)
        self.assertIn("Other eligibility requirements", answer)

    def test_milestone_not_eligibility_restriction(self):
        record = notice("policy", "Scholarship Notice")
        record["raw_text"] = "Students are eligible for second installment after passing fourth semester."
        self.state.set_active_notice(record)
        result = self.ask("She is in 7th semester. Is she eligible?")
        self.assertIn("does not establish eligibility", result)
        self.assertNotIn("does not meet the explicitly stated semester condition", result)

    def test_marks_threshold_reasoning(self):
        record = notice("policy", "Scholarship Notice")
        record["raw_text"] = "Applicants must have at least 60% marks in Class XII."
        self.state.set_active_notice(record)
        answer = self.ask("My friend has 55% in Class XII. Is she eligible?")
        self.assertIn("55% is below the explicit minimum marks requirement", answer)

    def test_age_at_admission_is_distinct_from_current_age(self):
        scheme = self.scheme_notice()
        self.state.set_active_notice(scheme)
        answer = self.ask("She is 24 years old. Is she eligible?")
        self.assertNotIn("does not meet the scheme's age condition", answer)
        answer = self.ask("She was 24 at admission. Is she eligible?")
        self.assertIn("does not meet the scheme's age condition", answer)

    def test_reviewed_guideline_not_attached_to_changed_notice_identity(self):
        scheme = self.scheme_notice()
        scheme["structured_data"]["reference_no"] = "REVISED"
        self.state.set_active_notice(scheme)
        answer = self.ask("My friend is in seventh semester. Is she applicable?")
        self.assertNotIn("jrc.ac.in", answer)
        self.assertEqual(len(sources_from_records(self.state.get_last_answer_records())), 1)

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
