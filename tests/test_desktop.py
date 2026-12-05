"""Widget integration tests. Run on a desktop with Tk support, no browser required."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from shared_ledger.app import Application
from shared_ledger.database import Database
from shared_ledger.demo import seed
from shared_ledger.domain import Draft, today
from shared_ledger.service import Service

ROOT = Path(__file__).resolve().parents[1]


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(self.temp.cleanup)
        self.database = Database(Path(self.temp.name) / "desktop.sqlite3")
        self.service = Service(self.database)
        user, ledger = seed(self.service)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.database.close)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.app = Application(self.root, self.database, self.service)
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.service.login(user)
        self.app.select_book(ledger)
        self.root.update()

    def test_all_pages_render_without_callback_errors(self):
        for page in [
            "home",
            "members",
            "records",
            "add",
            "reviews",
            "stats",
            "settlements",
            "logs",
            "settings",
            "books",
        ]:
            with self.subTest(page=page):
                self.app.show(page)
                self.root.update()
                self.assertTrue(self.app.scroll.content.winfo_children())
        self.assertEqual(self.errors, [])

    def test_title_edit_preserves_custom_shares(self):
        book = self.app.ledger
        users = sorted(row["user"] for row in self.service.members(book))[:2]
        draft = Draft("expense", "100", "before", "test", today(), self.service.user,
                      tuple(users), "custom", dict(zip(users, ["80", "20"])))
        record_id = self.service.submit(book, draft)
        self.app.editor_record = self.service.record(record_id)
        self.app.show("add", preserve_editor=True)
        self.app.editor.variables["title"].set("after")
        self.app.editor.submit()
        saved = self.service.record(record_id)
        self.assertEqual(saved["title"], "after")
        self.assertEqual({row["user"]: row["amount"] for row in saved["allocations"]},
                         dict(zip(users, [8000, 2000])))

    def test_editor_submit_and_review(self):
        self.app.show("add")
        editor = self.app.editor
        editor.variables["amount"].set("88.88")
        editor.variables["title"].set("桌面表单测试")
        editor.submit()
        record = self.service.records(self.app.ledger)[0]
        self.assertEqual(record["title"], "桌面表单测试")
        self.assertEqual(record["amount"], 8888)
        self.assertEqual(record["status"], "pending")
        self.service.login(2)
        self.service.review(record["id"], record["version"], True)
        self.app.show("stats")
        self.root.update()
        self.assertEqual(self.errors, [])

    def test_custom_editor_validation_and_correction(self):
        self.app.show("add")
        editor = self.app.editor
        editor.variables["amount"].set("10")
        editor.variables["title"].set("自定义分摊")
        editor.mode.set("custom")
        for uid in editor.participants:
            editor.shares[uid].set("0")
        editor.submit()
        self.assertEqual(self.app.page, "add")
        self.assertIn("合计", editor.error.cget("text"))
        first = next(iter(editor.shares))
        editor.shares[first].set("10")
        editor.submit()
        self.assertEqual(self.app.page, "records")
        self.assertEqual(self.errors, [])

    def test_invalid_fields_show_local_errors_and_do_not_save(self):
        self.app.show("add")
        editor = self.app.editor
        initial = len(self.service.records(self.app.ledger))
        for value in ["abc", "-1", "0", "1.234", "1000000000.01"]:
            with self.subTest(amount=value):
                editor.variables["amount"].set(value)
                self.assertTrue(editor.errors["amount"].cget("text"))
                self.assertIs(editor.errors["amount"].master, editor.inputs["amount"].master.master)
                editor.submit()
                self.assertEqual(len(self.service.records(self.app.ledger)), initial)
        editor.variables["amount"].set("10")
        self.assertEqual(editor.errors["amount"].cget("text"), "")
        self.assertTrue(editor.errors["title"].cget("text"))
        editor.variables["title"].set("有效名称")
        editor.variables["category"].set("")
        editor.variables["occurred"].set("2026-02-30")
        self.assertTrue(editor.errors["category"].cget("text"))
        self.assertTrue(editor.errors["occurred"].cget("text"))
        self.assertIs(editor.errors["occurred"].master, editor.inputs["occurred"].master.master)
        editor.mode.set("custom")
        uid = next(iter(editor.shares))
        editor.shares[uid].set("错误金额")
        self.assertTrue(editor.errors[f"share-{uid}"].cget("text"))
        self.assertIs(editor.errors[f"share-{uid}"].master, editor.share_entries[uid].master)
        editor.mode.set("equal")
        self.assertEqual(editor.errors[f"share-{uid}"].cget("text"), "")
        self.assertEqual(self.errors, [])

    def test_scaled_controls_and_keyboard_button_remain_usable(self):
        from shared_ledger.display import pixels
        from shared_ledger.widgets import AddButton, RoundedButton

        invoked = []
        surface = tk.Frame(self.root, bg="white")
        surface.pack()
        for scale in [1.0, 1.5, 2.0]:
            self.root.ui_scale = scale
            action = RoundedButton(surface, "确认", lambda value=scale: invoked.append(value))
            action.pack()
            action.inner.invoke()
            self.assertEqual(invoked[-1], scale)
            self.assertEqual(pixels(surface, 40), round(40 * scale))
            plus = AddButton(surface, lambda: None)
            plus.pack()
            self.assertEqual(int(plus.cget("width")), round(58 * scale))
            action.destroy()
            plus.destroy()
        self.assertEqual(len(invoked), 3)
        self.assertEqual(self.errors, [])

    def test_role_and_filters_stay_inside_the_page(self):
        from shared_ledger import dialogs

        self.app.show("members")
        host = tk.Frame(self.app.scroll.content, bg="white")
        host.pack()
        member = next(
            row for row in self.service.members(self.app.ledger) if row["role"] == "admin"
        )
        self.root.update_idletasks()
        height_before = self.app.scroll.content.winfo_reqheight()
        menu = dialogs.role(self.app, member, host, show=False)
        self.assertEqual(menu.entrycget(1, "state"), "disabled")
        menu.unpost()
        self.root.update_idletasks()
        self.assertEqual(self.app.scroll.content.winfo_reqheight(), height_before)
        ordinary = next(
            row for row in self.service.members(self.app.ledger) if row["role"] == "member"
        )
        menu = dialogs.role(self.app, ordinary, host, show=False)
        menu.invoke(0)
        self.assertEqual(self.service.member(self.app.ledger, ordinary["user"])["role"], "admin")
        self.root.update_idletasks()
        self.assertEqual(self.app.page, "members")
        self.assertFalse(any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children()))
        self.app.show("records")
        host = tk.Frame(self.app.scroll.content, bg="white")
        host.pack()
        form = dialogs.filters(self.app, host)
        form.inputs["minimum"].insert(0, "abc")
        form.submit()
        self.assertTrue(form.error.cget("text"))
        form.inputs["minimum"].delete(0, "end")
        form.inputs["category"].insert(0, "餐饮")
        form.submit()
        self.assertEqual(self.app.page, "records")
        self.assertEqual(self.app.query.category, "餐饮")
        self.assertFalse(any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children()))

    def test_collapsing_filters_removes_the_empty_area(self):
        from shared_ledger import dialogs

        self.app.show("records")
        self.root.update_idletasks()
        height = self.app.scroll.content.winfo_reqheight()
        query = self.app.query
        for _ in range(2):
            host = tk.Frame(self.app.scroll.content, bg="white")
            host.pack(fill="x")
            form = dialogs.filters(self.app, host)
            form.inputs["keyword"].insert(0, "尚未应用")
            self.root.update_idletasks()
            self.assertGreater(self.app.scroll.content.winfo_reqheight(), height)
            form.collapse()
            self.root.update_idletasks()
            self.assertEqual(self.app.scroll.content.winfo_reqheight(), height)
            self.assertEqual(self.app.query, query)
            self.assertEqual(self.app.page, "records")

    def test_role_and_closed_views(self):
        self.service.login(3)
        for page in ["members", "reviews", "settings", "logs"]:
            self.app.show(page)
            self.root.update()
        self.assertFalse(self.app.manager())
        self.assertEqual(self.errors, [])

    def test_dialogs_cancel_and_register(self):
        from shared_ledger.dialogs import Form, field

        saved = []
        form = Form(
            self.app, "输入验证", [field("name", "名称")], lambda values: saved.append(values)
        )
        form.inputs["name"].insert(0, "测试")
        form.submit()
        self.assertEqual(saved, [{"name": "测试"}])
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
