import unittest
from engine import classify_request, next_question, resolution_after_tests, merge_stakeholder_position


class RequirementTests(unittest.TestCase):
    def test_ambiguous_dashboard_report_is_bug_with_contextual_question(self):
        result = classify_request("The collection dashboard is showing incorrect numbers.")
        self.assertEqual(result["kind"], "bug")
        self.assertIn("date", next_question("The collection dashboard is showing incorrect numbers.", [] )["text"].lower())

    def test_productivity_statement_is_requirement_not_solution_approval(self):
        result = classify_request("We need AI to improve agent productivity.")
        self.assertEqual(result["kind"], "feature")
        self.assertFalse(result["sufficient_context"])

    def test_after_hours_calling_is_not_assumed_to_be_a_bug(self):
        result = classify_request("The system is not allowing agents to call customers after 7 PM. Please fix this.")
        self.assertEqual(result["kind"], "configuration")
        self.assertIn("policy", result["rationale"].lower())

    def test_duplicate_history_is_detected(self):
        current = "Collection dashboard is showing incorrect numbers"
        prior = "Collection dashboard is showing incorrect numbers"
        self.assertEqual(classify_request(current, [prior])["kind"], "duplicate")

    def test_policy_assertion_without_runtime_evidence_stays_configuration(self):
        original = classify_request("The system is not allowing agents to call customers after 7 PM. Please fix this.")
        revised = classify_request("The system is not allowing agents to call customers after 7 PM. Please fix this. Our approved policy allows this segment to call until 9 PM.")
        self.assertEqual(original["kind"], "configuration")
        self.assertEqual(revised["kind"], "configuration")

    def test_failed_test_escalates_without_claiming_resolution(self):
        result = resolution_after_tests(passed=False, test_output="expected 104; got 99")
        self.assertEqual(result["status"], "escalated")
        self.assertFalse(result["resolved"])
        self.assertIn("expected 104", result["summary"])

    def test_conflicting_stakeholder_positions_are_preserved(self):
        merged = merge_stakeholder_position([], "Ops", "Require export by default")
        merged = merge_stakeholder_position(merged, "Compliance", "Export must be disabled")
        self.assertEqual(len(merged["positions"]), 2)
        self.assertTrue(merged["conflict"])
        self.assertFalse(merged["approved"])


if __name__ == "__main__":
    unittest.main()
