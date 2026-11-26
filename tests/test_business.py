"""Business regression tests using isolated databases and exact integer assertions."""

import json
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from shared_ledger.database import Database
from shared_ledger.domain import (
    Draft,
    LedgerError,
    Query,
    allocate,
    balances,
    cents,
    day,
    money,
    month,
    today,
    transfer_plan,
)
from shared_ledger.service import Service

ROOT = Path(__file__).resolve().parents[1]
(ROOT / "build").mkdir(exist_ok=True)


class MoneyTests(unittest.TestCase):
    def test_exact_amounts(self):
        self.assertEqual(cents("0.01"), 1)
        self.assertEqual(cents("1000000000.00"), 100_000_000_000)
        self.assertEqual(money(-123456), "-¥1,234.56")

    def test_invalid_amounts(self):
        for value in ["0", "-1", "NaN", "1e2", "1.001", "inf", "1000000000.01", "", "a"]:
            with self.subTest(value=value), self.assertRaises(LedgerError):
                cents(value)

    def test_dates(self):
        self.assertEqual(day("2024-02-29"), "2024-02-29")
        for value in ["2025-02-29", "2026-13-01", "2026-1-01", "0000-01-01"]:
            with self.subTest(value=value), self.assertRaises(LedgerError):
                day(value)
        with self.assertRaises(LedgerError):
            day((date.today() + timedelta(days=1)).isoformat())
        with self.assertRaises(LedgerError):
            month("2026-13")

    def test_expense_rounding(self):
        rows = allocate(10000, (1, 2, 3), "expense")
        self.assertEqual([row.amount for row in rows], [3334] * 3)
        net = balances({"kind": "expense", "actor": 1, "allocations": [vars(row) for row in rows]})
        self.assertEqual(net, {1: 6668, 2: -3334, 3: -3334})
        self.assertEqual(sum(net.values()), 0)

    def test_income_remainder(self):
        rows = allocate(10000, (3, 1, 2), "income")
        self.assertEqual(
            [(row.user, row.amount) for row in rows], [(1, 3334), (2, 3333), (3, 3333)]
        )

    def test_custom_allocations(self):
        self.assertEqual(
            sum(row.amount for row in allocate(100, (1, 2), "expense", "custom", {1: "0", 2: "1"})),
            100,
        )
        for shares in [{1: "1"}, {1: "1", 2: "1"}, {1: "-1", 2: "2"}]:
            with self.assertRaises(LedgerError):
                allocate(100, (1, 2), "expense", "custom", shares)

    def test_duplicate_and_empty_members(self):
        for ids in [(), (1, 1)]:
            with self.assertRaises(LedgerError):
                allocate(100, ids, "expense")

    def test_random_settlement_conservation(self):
        rng = random.Random(240017)
        for _ in range(300):
            values = [rng.randint(-100000, 100000) for _ in range(6)]
            values.append(-sum(values))
            net = dict(enumerate(values, 1))
            remainder = net.copy()
            plan = transfer_plan(net)
            for payer, payee, amount in plan:
                self.assertGreater(amount, 0)
                remainder[payer] += amount
                remainder[payee] -= amount
            self.assertTrue(all(value == 0 for value in remainder.values()))


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "账本.sqlite3"
        self.db = Database(self.path)
        self.addCleanup(self.db.close)
        self.s = Service(self.db)
        self.owner, self.admin, self.member, self.outsider = [
            self.s.register(name) for name in ["我", "林同学", "陈同学", "外部用户"]
        ]
        self.s.login(self.owner)
        self.book = self.s.create_book("家庭共享账本")
        for uid in [self.admin, self.member]:
            invitation = self.s.invite(self.book, uid)
            self.s.login(uid)
            self.s.respond(invitation, "accept")
            self.s.login(self.owner)
        self.s.set_role(self.book, self.admin, "admin")
        self.draft = Draft(
            "expense",
            "100",
            "午餐",
            "餐饮",
            today(),
            self.owner,
            (self.owner, self.admin, self.member),
        )

    def submit(self, draft=None):
        return self.s.submit(self.book, draft or self.draft)

    def approve(self, record):
        self.s.login(self.admin)
        self.s.review(record, self.s.record(record)["version"], True)
        self.s.login(self.owner)

    def test_administrator_cannot_be_removed_until_another_is_assigned(self):
        with self.assertRaises(LedgerError):
            self.s.set_role(self.book, self.admin, "member")
        self.s.set_role(self.book, self.member, "admin")
        self.s.set_role(self.book, self.admin, "member")
        self.assertEqual(self.s.member(self.book, self.admin)["role"], "member")
        with self.assertRaises(LedgerError):
            self.s.set_role(self.book, self.member, "member")

    def test_two_person_ledger_automatically_has_an_administrator(self):
        book = self.s.create_book("两人账本")
        invitation = self.s.invite(book, self.outsider)
        self.s.login(self.outsider)
        self.s.respond(invitation, "accept")
        self.assertEqual(self.s.access(book)["role"], "admin")
        self.s.login(self.owner)
        with self.assertRaises(LedgerError):
            self.s.set_role(book, self.outsider, "member")
        # A legacy two-person ledger is repaired on login as well.
        self.db.execute(
            "UPDATE members SET role='member' WHERE ledger=? AND user=?", (book, self.outsider)
        )
        self.s.login(self.owner)
        self.assertEqual(self.s.member(book, self.outsider)["role"], "admin")

    def test_register_and_login(self):
        for value in ["我", "", "\nname"]:
            with self.assertRaises(LedgerError):
                self.s.register(value)
        with self.assertRaises(LedgerError):
            self.s.login(9999)

    def test_book_contract(self):
        for args in [("", "CNY"), ("name", "人民币"), ("name", "CN")]:
            with self.assertRaises(LedgerError):
                self.s.create_book(*args)
        self.s.rename(self.book, "新名称", "说明")
        self.assertEqual(self.s.book(self.book)["name"], "新名称")

    def test_invite_reject_revoke(self):
        invitation = self.s.invite(self.book, self.outsider)
        with self.assertRaises(LedgerError):
            self.s.invite(self.book, self.outsider)
        self.s.login(self.outsider)
        self.s.respond(invitation, "reject")
        with self.assertRaises(LedgerError):
            self.s.respond(invitation, "accept")
        self.s.login(self.owner)
        invitation = self.s.invite(self.book, self.outsider)
        self.s.respond(invitation, "revoke")
        self.assertEqual(self.s.invitations()[0]["status"], "revoked")

    def test_invitation_recipient_only(self):
        invitation = self.s.invite(self.book, self.outsider)
        self.s.login(self.member)
        with self.assertRaises(LedgerError):
            self.s.respond(invitation, "accept")

    def test_permissions(self):
        self.s.login(self.member)
        for callback in [
            lambda: self.s.set_role(self.book, self.admin, "member"),
            lambda: self.s.set_budget(self.book, today()[:7], "*", "100"),
            lambda: self.s.invite(self.book, self.outsider),
            lambda: self.s.close_book(self.book),
        ]:
            with self.assertRaises(LedgerError):
                callback()
        self.s.login(self.outsider)
        for callback in [
            lambda: self.s.records(self.book),
            lambda: self.s.logs(self.book),
            lambda: self.s.statistics(self.book),
            lambda: self.s.members(self.book),
        ]:
            with self.assertRaises(LedgerError):
                callback()
        self.assertEqual(self.s.books(), [])

    def test_pending_not_in_statistics(self):
        record = self.submit()
        self.assertEqual(self.s.record(record)["status"], "pending")
        self.assertEqual(self.s.statistics(self.book)["expense"], 0)
        self.approve(record)
        self.assertEqual(self.s.statistics(self.book)["expense"], 10000)

    def test_self_review_forbidden(self):
        record = self.submit()
        with self.assertRaises(LedgerError):
            self.s.review(record, 1, True)
        self.assertEqual(self.s.record(record)["version"], 1)
        self.assertEqual(self.s.postings(self.book), [])

    def test_idempotent_submission(self):
        first = self.s.submit(self.book, self.draft, "same-request")
        second = self.s.submit(self.book, self.draft, "same-request")
        self.assertEqual(first, second)
        self.assertEqual(len(self.s.records(self.book)), 1)

    def test_rejection_edit_and_stale_version(self):
        record = self.submit()
        self.s.login(self.admin)
        self.s.review(record, 1, False, "金额待核对")
        self.s.login(self.owner)
        with self.assertRaises(LedgerError):
            self.s.edit(record, 1, self.draft)
        self.s.edit(record, 2, replace(self.draft, amount="80"))
        self.assertEqual(self.s.record(record)["amount"], 8000)
        self.assertEqual(self.s.record(record)["status"], "pending")
        self.assertEqual(self.s.record(record)["version"], 3)

    def test_withdraw_state(self):
        record = self.submit()
        self.s.withdraw(record, 1)
        with self.assertRaises(LedgerError):
            self.s.edit(record, 2, self.draft)
        self.s.login(self.admin)
        with self.assertRaises(LedgerError):
            self.s.review(record, 2, True)

    def test_approved_cannot_edit(self):
        record = self.submit()
        self.approve(record)
        with self.assertRaises(LedgerError):
            self.s.edit(record, 2, self.draft)

    def test_custom_failure_rolls_back(self):
        before = len(self.s.logs(self.book))
        with self.assertRaises(LedgerError):
            self.submit(replace(self.draft, mode="custom", shares={self.owner: "50"}))
        self.assertEqual(self.s.records(self.book), [])
        self.assertEqual(len(self.s.logs(self.book)), before)

    def test_cross_book_actor(self):
        with self.assertRaises(LedgerError):
            self.submit(replace(self.draft, actor=self.outsider))
        with self.assertRaises(LedgerError):
            self.submit(replace(self.draft, participants=(self.outsider,)))

    def test_correction_pending_and_approved(self):
        original = self.submit()
        self.approve(original)
        correction = self.s.submit(self.book, replace(self.draft, amount="150"), corrects=original)
        self.assertEqual(self.s.statistics(self.book)["expense"], 10000)
        self.approve(correction)
        self.assertEqual(self.s.statistics(self.book)["expense"], 15000)
        self.assertEqual(self.s.record(original)["replaced_by"], correction)
        with self.assertRaises(LedgerError):
            self.s.submit(self.book, self.draft, corrects=original)

    def test_correction_dates_before_settlement(self):
        old_day = (date.today() - timedelta(days=3)).isoformat()
        original = self.submit(replace(self.draft, occurred=old_day))
        self.approve(original)
        correction = self.s.submit(
            self.book, replace(self.draft, amount="120", occurred=today()), corrects=original
        )
        self.approve(correction)
        rows = self.s.postings(self.book)
        self.assertEqual([row["occurred"] for row in rows], [old_day, old_day, today()])
        self.assertEqual(
            sum(
                json.loads(row["balances"]).get(str(self.admin), 0)
                for row in rows
                if row["occurred"] <= old_day
            ),
            0,
        )

    def test_closed_book_allows_existing_confirmation(self):
        record = self.submit()
        self.approve(record)
        self.s.settle(self.book, today())
        transfer = self.s.settlements(self.book)[0]["transfers"][0]
        for uid in [self.owner, self.admin, self.member]:
            self.s.login(uid)
            self.s.vote_close(self.book)
        self.s.login(self.owner)
        self.s.close_book(self.book)
        self.s.login(transfer["payer"])
        self.s.confirm(transfer["id"])
        self.assertTrue(self.s.settlements(self.book)[0]["transfers"][0]["payer_confirmed"])

    def test_exited_member_in_historical_correction(self):
        record = self.submit()
        self.approve(record)
        self.s.settle(self.book, today())
        for transfer in self.s.settlements(self.book)[0]["transfers"]:
            for uid in [transfer["payer"], transfer["payee"]]:
                self.s.login(uid)
                self.s.confirm(transfer["id"])
        self.s.login(self.member)
        self.s.leave(self.book)
        self.s.login(self.owner)
        correction = self.s.submit(self.book, replace(self.draft, amount="120"), corrects=record)
        self.approve(correction)
        self.s.settle(self.book, today())
        self.s.login(self.member)
        rows = self.s.settlements(self.book)[0]["transfers"]
        self.assertTrue(rows)
        self.assertTrue(all(self.member in {row["payer"], row["payee"]} for row in rows))

    def test_competing_correction_approval(self):
        original = self.submit()
        self.approve(original)
        first = self.s.submit(self.book, replace(self.draft, amount="150"), corrects=original)
        second = self.s.submit(self.book, replace(self.draft, amount="160"), corrects=original)
        self.approve(first)
        self.s.login(self.admin)
        with self.assertRaises(LedgerError):
            self.s.review(second, 1, True)
        self.assertEqual(self.s.statistics(self.book)["expense"], 15000)

    def test_void_reversal(self):
        record = self.submit()
        self.approve(record)
        self.s.void(record, 2, "重复报账")
        self.assertEqual(self.s.statistics(self.book)["expense"], 0)
        rows = self.s.postings(self.book)
        net = {}
        for row in rows:
            for uid, value in json.loads(row["balances"]).items():
                net[uid] = net.get(uid, 0) + value
        self.assertTrue(all(value == 0 for value in net.values()))

    def test_settlement_confirmations(self):
        record = self.submit()
        self.approve(record)
        settlement = self.s.settle(self.book, today())
        transfers = self.s.settlements(self.book)[0]["transfers"]
        self.assertEqual(sum(row["amount"] for row in transfers), 6668)
        for transfer in transfers:
            self.s.login(self.outsider)
            with self.assertRaises(LedgerError):
                self.s.confirm(transfer["id"])
            self.s.login(transfer["payer"])
            self.s.confirm(transfer["id"])
            self.s.login(transfer["payee"])
            self.s.confirm(transfer["id"])
        self.s.login(self.owner)
        self.assertTrue(self.s.settlements(self.book)[0]["complete"])
        self.assertEqual(self.s.settlements(self.book)[0]["id"], settlement)
        with self.assertRaises(LedgerError):
            self.s.settle(self.book, today())

    def test_frozen_settlement_not_changed(self):
        record = self.submit()
        self.approve(record)
        self.s.settle(self.book, today())
        original = self.s.settlements(self.book)[0]
        correction = self.s.submit(self.book, replace(self.draft, amount="200"), corrects=record)
        self.approve(correction)
        self.assertEqual(self.s.settlements(self.book)[0], original)
        self.s.settle(self.book, today())
        self.assertEqual(len(self.s.settlements(self.book)), 2)

    def test_income_and_expense_netting(self):
        expense = self.submit()
        self.approve(expense)
        income = self.submit(replace(self.draft, kind="income", amount="100.02"))
        self.approve(income)
        self.s.settle(self.book, today())
        self.assertEqual(self.s.settlements(self.book)[0]["transfers"], [])

    def test_cutoff_excludes_later_records(self):
        record = self.submit()
        self.approve(record)
        with self.assertRaises(LedgerError):
            self.s.settle(self.book, "2000-01-01")
        self.assertEqual(len(self.s.postings(self.book, unsettled=True)), 1)

    def test_query_combinations(self):
        record = self.submit()
        self.approve(record)
        query = Query(
            category="餐饮",
            member=self.member,
            minimum="90",
            maximum="100",
            status="approved",
            kind="expense",
            start=today(),
            end=today(),
            keyword="午",
        )
        self.assertEqual(len(self.s.records(self.book, query)), 1)
        self.assertEqual(self.s.records(self.book, replace(query, category="购物")), [])
        with self.assertRaises(LedgerError):
            self.s.records(self.book, Query(minimum="100", maximum="50"))

    def test_budget_usage(self):
        record = self.submit()
        self.approve(record)
        self.s.set_budget(self.book, today()[:7], "*", "120")
        row = self.s.budgets(self.book, today()[:7])[0]
        self.assertAlmostEqual(row["percentage"], 10000 / 120)
        self.assertEqual(row["remaining"], 2000)
        self.s.set_budget(self.book, today()[:7], "*", "80")
        self.assertEqual(self.s.budgets(self.book, today()[:7])[0]["remaining"], -2000)

    def test_member_exit_and_reinvite(self):
        self.s.login(self.member)
        self.s.leave(self.book)
        with self.assertRaises(LedgerError):
            self.submit()
        self.assertEqual(self.s.records(self.book), [])
        self.s.login(self.owner)
        invite = self.s.invite(self.book, self.member)
        self.s.login(self.member)
        self.s.respond(invite, "accept")
        self.assertTrue(self.s.access(self.book)["active"])

    def test_owner_cannot_leave(self):
        with self.assertRaises(LedgerError):
            self.s.leave(self.book)
        self.s.transfer_owner(self.book, self.admin)
        self.s.leave(self.book)
        self.s.login(self.admin)
        self.assertEqual(self.s.access(self.book)["role"], "owner")

    def test_exit_refuses_pending_and_debt(self):
        record = self.submit()
        self.s.login(self.member)
        with self.assertRaises(LedgerError):
            self.s.leave(self.book)
        self.s.login(self.owner)
        self.approve(record)
        self.s.login(self.member)
        with self.assertRaises(LedgerError):
            self.s.leave(self.book)

    def test_close_pending_and_unanimous_vote(self):
        record = self.submit()
        with self.assertRaises(LedgerError):
            self.s.close_book(self.book)
        self.approve(record)
        with self.assertRaises(LedgerError):
            self.s.close_book(self.book)
        for uid in [self.owner, self.admin, self.member]:
            self.s.login(uid)
            self.s.vote_close(self.book)
        self.s.login(self.owner)
        self.s.close_book(self.book)
        self.assertTrue(self.s.book(self.book)["closed"])
        with self.assertRaises(LedgerError):
            self.submit()
        self.assertEqual(len(self.s.records(self.book)), 1)

    def test_vote_invalidated_by_change(self):
        self.s.vote_close(self.book)
        self.s.set_budget(self.book, today()[:7], "*", "100")
        self.assertEqual(self.db.rows("SELECT * FROM close_votes"), [])

    def test_member_logs_are_scoped(self):
        self.submit()
        self.s.login(self.member)
        self.assertFalse(any(row["action"] == "submit" for row in self.s.logs(self.book)))

    def test_atomic_rollback_after_partial_writes(self):
        record = self.submit()
        self.s.login(self.admin)
        original = self.s.log

        def fail(*_args, **_kwargs):
            raise RuntimeError("injected failure after record and posting writes")

        self.s.log = fail
        with self.assertRaises(RuntimeError):
            self.s.review(record, 1, True)
        self.s.log = original
        self.assertEqual(self.s.record(record)["status"], "pending")
        self.assertEqual(self.s.postings(self.book), [])
        self.assertEqual(self.db.rows("SELECT * FROM reviews"), [])

    def test_persistence_backup_and_foreign_keys(self):
        record = self.submit()
        backup = self.path.parent / "backup.sqlite3"
        self.db.backup(backup)
        other = Database(backup)
        self.addCleanup(other.close)
        self.assertEqual(Service(other, self.owner).record(record)["title"], "午餐")
        with self.assertRaises(LedgerError):
            self.db.backup(backup)
        with self.assertRaises(sqlite3.IntegrityError), self.db.atomic():
            self.db.insert(
                "members", {"ledger": 999, "user": 999, "role": "member", "joined": today()}
            )

    def test_two_connections_stale_version(self):
        record = self.submit()
        other = Database(self.path)
        self.addCleanup(other.close)
        second = Service(other, self.owner)
        snapshot = second.record(record)
        self.s.edit(record, 1, replace(self.draft, amount="150"))
        with self.assertRaises(LedgerError):
            second.edit(record, snapshot["version"], self.draft)

    def test_unknown_database_version(self):
        path = self.path.parent / "future.sqlite3"
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("PRAGMA user_version=999")
        with self.assertRaises(LedgerError):
            Database(path)


if __name__ == "__main__":
    unittest.main()
