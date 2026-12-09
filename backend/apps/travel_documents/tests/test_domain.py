import unittest
from datetime import date

from apps.travel_documents.domain import (INFORMATIONAL_DISCLAIMER, SIMULATED_DATASET_LABEL, DocumentType as D,
                                          FindingStatus as F, HeldDocument, Requirement, VerificationStatus as V,
                                          add_months, evaluate_documents)

TODAY = date(2026, 12, 6)
LAST_TRAVEL_DAY = date(2027, 2, 10)           # passport must be valid until 2027-08-10
PASSPORT = Requirement(D.PASSPORT, min_validity_months_after_travel=6, how_to_obtain="Apply at your passport office.")
VISA = Requirement(D.VISA, how_to_obtain="Apply through the embassy.")


def run(requirements, held):
    return evaluate_documents(requirements, held, last_travel_date=LAST_TRAVEL_DAY, today=TODAY)


class AddMonthsTests(unittest.TestCase):
    def test_calendar_edges(self):
        self.assertEqual(add_months(date(2026, 12, 6), 6), date(2027, 6, 6))
        self.assertEqual(add_months(date(2027, 1, 31), 1), date(2027, 2, 28))
        self.assertEqual(add_months(date(2028, 1, 31), 1), date(2028, 2, 29))
        self.assertEqual(add_months(date(2026, 11, 15), 3), date(2027, 2, 15))
        self.assertEqual(add_months(date(2026, 5, 1), 0), date(2026, 5, 1))


class DocumentCheckTests(unittest.TestCase):
    def status(self, held, requirement=PASSPORT):
        return run([requirement], held).findings[0].status

    def test_missing(self):
        self.assertIs(self.status([]), F.MISSING)
        self.assertIs(self.status([HeldDocument(D.VISA, date(2030, 1, 1), V.VERIFIED)]), F.MISSING)  # wrong type

    def test_ok_when_valid_long_enough_and_verified(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2030, 1, 1), V.VERIFIED)]), F.OK)

    def test_pending_verification(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2030, 1, 1), V.PENDING)]), F.PENDING_VERIFICATION)

    def test_expired(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2026, 12, 5), V.VERIFIED)]), F.EXPIRED)

    def test_expires_on_the_day_it_is_checked_is_still_unexpired_but_too_short(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, TODAY, V.VERIFIED)]), F.EXPIRES_TOO_SOON)

    def test_validity_rule_boundary(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2027, 8, 10), V.VERIFIED)]), F.OK)
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2027, 8, 9), V.VERIFIED)]), F.EXPIRES_TOO_SOON)

    def test_no_validity_rule_means_valid_on_last_travel_day(self):
        self.assertIs(self.status([HeldDocument(D.VISA, LAST_TRAVEL_DAY, V.VERIFIED)], VISA), F.OK)
        self.assertIs(self.status([HeldDocument(D.VISA, date(2027, 2, 9), V.VERIFIED)], VISA), F.EXPIRES_TOO_SOON)

    def test_rejected_only_is_reported_as_rejected(self):
        self.assertIs(self.status([HeldDocument(D.PASSPORT, date(2030, 1, 1), V.REJECTED)]), F.REJECTED)

    def test_rejected_documents_are_ignored_when_another_is_usable(self):
        held = [HeldDocument(D.PASSPORT, date(2031, 1, 1), V.REJECTED), HeldDocument(D.PASSPORT, date(2030, 1, 1), V.VERIFIED)]
        self.assertIs(self.status(held), F.OK)

    def test_best_candidate_wins(self):
        held = [HeldDocument(D.PASSPORT, date(2025, 1, 1), V.VERIFIED),      # expired
                HeldDocument(D.PASSPORT, date(2031, 1, 1), V.PENDING)]       # valid, unverified
        self.assertIs(self.status(held), F.PENDING_VERIFICATION)

    def test_messages_explain_the_problem_and_how_to_fix_it(self):
        result = run([PASSPORT, VISA], [HeldDocument(D.PASSPORT, date(2027, 6, 1), V.VERIFIED)])
        by_type = {f.requirement.document_type: f for f in result.findings}
        self.assertIn("2027-06-01", by_type[D.PASSPORT].message)
        self.assertIn("2027-08-10", by_type[D.PASSPORT].message)
        self.assertIn("passport office", by_type[D.PASSPORT].message)
        self.assertIn("embassy", by_type[D.VISA].message)
        self.assertTrue(result.has_issues)
        self.assertEqual(len(result.issues), 2)

    def test_every_result_carries_the_informational_and_simulated_labels(self):
        result = run([PASSPORT], [])
        self.assertEqual(result.disclaimer, INFORMATIONAL_DISCLAIMER)
        self.assertEqual(result.dataset_label, SIMULATED_DATASET_LABEL)
        self.assertIn("not an official government decision", result.disclaimer)
        self.assertIn("Simulated", result.dataset_label)

    def test_pending_verification_is_not_counted_as_an_issue(self):
        result = run([PASSPORT], [HeldDocument(D.PASSPORT, date(2030, 1, 1), V.PENDING)])
        self.assertFalse(result.has_issues)


if __name__ == "__main__":
    unittest.main()
