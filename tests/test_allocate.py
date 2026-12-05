import unittest

from shared_ledger.domain import Allocation, LedgerError, allocate


class AllocationTests(unittest.TestCase):
    def test_single_expense(self):
        self.assertEqual(allocate(1, [7], "expense"), [Allocation(7, 1)])

    def test_divisible_expense(self):
        self.assertEqual(allocate(6, [2, 1], "expense"), [Allocation(1, 3), Allocation(2, 3)])

    def test_expense_rounds_up(self):
        self.assertEqual(allocate(10000, [1, 2, 3], "expense"), [Allocation(i, 3334) for i in (1, 2, 3)])

    def test_expense_below_participant_count(self):
        self.assertEqual(allocate(1, [1, 2], "expense"), [Allocation(1, 1), Allocation(2, 1)])

    def test_divisible_income(self):
        self.assertEqual(allocate(4, [1, 2], "income"), [Allocation(1, 2), Allocation(2, 2)])

    def test_income_remainder_order(self):
        self.assertEqual(allocate(2, [8, 3, 5], "income"), [Allocation(3, 1), Allocation(5, 1), Allocation(8, 0)])

    def test_custom_zero_share(self):
        self.assertEqual(allocate(1, [1, 2], "expense", "custom", {1:"0", 2:"0.01"}), [Allocation(1, 0), Allocation(2, 1)])

    def test_unknown_kind(self):
        with self.assertRaises(LedgerError):
            allocate(1, [1], "other")

    def test_unknown_mode(self):
        with self.assertRaises(LedgerError):
            allocate(1, [1], "income", "other")

    def test_empty_participants(self):
        with self.assertRaises(LedgerError):
            allocate(1, [], "expense")

    def test_duplicate_participants(self):
        with self.assertRaises(LedgerError):
            allocate(1, [1, 1], "expense")

    def test_missing_share(self):
        with self.assertRaises(LedgerError):
            allocate(1, [1, 2], "income", "custom", {1:"0.01"})

    def test_wrong_sum(self):
        with self.assertRaises(LedgerError):
            allocate(2, [1], "expense", "custom", {1:"0.01"})

    def test_negative_share(self):
        with self.assertRaises(LedgerError):
            allocate(1, [1], "expense", "custom", {1:"-0.01"})
