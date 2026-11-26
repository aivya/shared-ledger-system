"""Desktop application lifecycle and navigation, with no HTTP component."""

import argparse
import sqlite3
import sys
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import messagebox

from . import dialogs
from .database import Database
from .display import configure_scaling, enable_dpi_awareness, pixels
from .domain import LedgerError, Query, today
from .pages import PAGES
from .service import Service
from .widgets import (
    BG,
    BLUE,
    FONT,
    MUTED,
    PALE,
    AddButton,
    Choice,
    ScrollPage,
    button,
    configure_theme,
    heading,
    label,
)

TITLES = {
    "books": "我的账本",
    "members": "成员管理",
    "records": "收支明细",
    "add": "新增收支",
    "reviews": "收支审核",
    "stats": "统计与预算",
    "settlements": "成员结算",
    "logs": "操作日志",
    "settings": "账本设置",
}


class Application:
    def __init__(self, root, database, service=None):
        self.root = root
        self.database = database
        self.service = service or Service(database)
        self.ledger = None
        self.page = "books"
        self.period = today()[:7]
        self.query = Query()
        self.show_all_dates = False
        self.review_status = "pending"
        self.editor_record = None
        self.editor = None
        self.scroll = None
        self.names = {}
        self.root.title("家庭共享账本 · Python 桌面版")
        configure_scaling(root)
        height = min(pixels(root, 1340), self.root.winfo_screenheight() - 100)
        width = min(pixels(root, 760), self.root.winfo_screenwidth() - 80)
        left = max(0, (self.root.winfo_screenwidth() - width) // 2)
        top = max(0, (self.root.winfo_screenheight() - height - 40) // 2)
        self.root.geometry(f"{width}x{height}+{left}+{top}")
        self.root.minsize(min(width, pixels(root, 640)), min(height, pixels(root, 650)))
        configure_theme(root)
        self.toolbar = tk.Frame(root, bg=BG, padx=pixels(root, 24), pady=pixels(root, 10))
        self.toolbar.pack(side="top", fill="x")
        self.status = label(root, "", 10, MUTED, padx=24, pady=6)
        self.status.pack(side="bottom", fill="x")
        self.nav = tk.Frame(root, bg=BG, padx=pixels(root, 12), pady=pixels(root, 10))
        self.nav.pack(side="bottom", fill="x")
        self.container = tk.Frame(root, bg=BG)
        self.container.pack(fill="both", expand=True)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.report_callback_exception = self.unexpected_error
        self.root.bind("<F5>", lambda _event: self.refresh())
        self.refresh()

    def name(self, user):
        return self.names.get(user, f"用户 #{user}")

    def current_book(self):
        return self.service.book(self.ledger)

    def membership(self):
        return self.service.access(self.ledger, active=False)

    def writable(self):
        return bool(
            self.ledger and self.membership()["active"] and not self.current_book()["closed"]
        )

    def manager(self):
        return self.writable() and self.membership()["role"] in {"owner", "admin"}

    def owner(self):
        return bool(
            self.ledger and self.membership()["active"] and self.membership()["role"] == "owner"
        )

    def notify(self, value):
        self.status.configure(text=value)

    def show(self, page, preserve_editor=False):
        if page not in PAGES:
            raise LedgerError("页面不存在")
        if not preserve_editor:
            self.editor_record = None
        if page == "home":
            self.period = today()[:7]
        self.page = page
        self.refresh()

    def select_book(self, ledger):
        self.service.access(ledger, active=False)
        self.ledger = ledger
        self.query = Query()
        self.show_all_dates = False
        self.show("home")

    def switch_user(self, _event=None):
        user = self.identity.get()
        if user:
            self.service.login(user)
        else:
            self.service.user = 0
        self.ledger = None
        self.query = Query()
        self.show("books")

    def perform(self, callback, success="操作成功，已保存"):
        try:
            result = callback()
        except LedgerError as error:
            messagebox.showerror("操作未完成", str(error), parent=self.root)
            return None
        self.refresh()
        self.notify(success)
        return result

    def confirm(self, title, message, callback):
        if messagebox.askyesno(title, message, parent=self.root):
            self.perform(callback)

    def refresh(self):
        self.names = {user["id"]: user["name"] for user in self.service.users()}
        for child in self.toolbar.winfo_children():
            child.destroy()
        for child in self.nav.winfo_children():
            child.destroy()
        label(self.toolbar, "本机身份", 10, MUTED).pack(side="left", padx=(0, 10))
        options = [(0, "请选择用户")] + [(uid, name) for uid, name in self.names.items()]
        self.identity = Choice(self.toolbar, options, self.service.user, width=14)
        self.identity.pack(side="left")
        self.identity.widget.bind("<<ComboboxSelected>>", self.switch_user)
        button(self.toolbar, "注册", lambda: dialogs.register(self), False).pack(side="left")
        if self.service.user:
            button(self.toolbar, "账本 / 邀请", lambda: self.show("books"), False).pack(side="left")
        if self.ledger:
            button(self.toolbar, "设置", lambda: self.show("settings"), False).pack(side="right")
        if self.scroll:
            self.scroll.destroy()
        self.editor = None
        self.scroll = ScrollPage(self.container)
        self.scroll.pack(fill="both", expand=True)
        parent = self.scroll.content
        if not self.service.user:
            heading(parent, "家庭共享账本", 29)
            label(parent, "一起记账，清晰分担", 20, BLUE, True).pack(anchor="w", pady=24)
            label(
                parent,
                "选择本机用户或注册后新建账本。\n无需浏览器和本地服务器。",
                color=MUTED,
                justify="left",
            ).pack(anchor="w", pady=18)
            button(parent, "注册新用户", lambda: dialogs.register(self)).pack(fill="x", pady=20)
            self.notify("本机身份切换用于课程演示，不是联网认证。")
            return
        if not self.ledger:
            self.page = "books"
        title = self.current_book()["name"] if self.page == "home" else TITLES[self.page]
        top = tk.Frame(parent, bg=BG)
        top.pack(fill="x", pady=(6, 22))
        if self.ledger and self.page not in {"home", "records", "settlements", "books"}:
            back = button(top, "‹", lambda: self.show("home"), False)
            back.configure(
                font=(FONT, 34, "bold"), fg="#22364f", padx=pixels(self.root, 16), pady=0
            )
            back.pack(side="left", padx=(0, pixels(self.root, 14)))
        label(top, title, 28, bold=True).pack(side="left")
        if self.ledger:
            if self.current_book()["closed"]:
                label(parent, "账本已关闭：可查询历史及确认已有转账", color="#b77d36").pack(
                    anchor="w"
                )
            for index, (page, caption) in enumerate(
                [
                    ("home", "首页"),
                    ("records", "明细"),
                    ("add", "＋"),
                    ("settlements", "结算"),
                    ("reviews", "审核"),
                ]
            ):
                self.nav.columnconfigure(index, weight=1, uniform="nav")
                if page == "add":
                    AddButton(self.nav, lambda: self.show("add")).grid(row=0, column=index)
                    continue
                widget = button(self.nav, caption, lambda key=page: self.show(key), False)
                widget.configure(
                    font=(
                        FONT,
                        22 if page == "add" else 17,
                        "bold" if page == self.page else "normal",
                    ),
                    fg=BLUE if page == self.page else "#8a9bb2",
                    bg=PALE if page == "add" else BG,
                )
                widget.grid(row=0, column=index, sticky="ew", padx=4)
        try:
            PAGES[self.page](self, parent)
        except LedgerError as error:
            label(parent, str(error), color="#b95e5e", wraplength=600).pack(pady=30)
        self.notify("已自动保存 · F5 刷新")

    def unexpected_error(self, kind, value, trace):
        error_path = self.database.path.parent / "error.log"
        with error_path.open("a", encoding="utf-8") as handle:
            traceback.print_exception(kind, value, trace, file=handle)
        messagebox.showerror(
            "程序错误", f"操作未完成，请保留错误日志：\n{error_path}\n{value}", parent=self.root
        )

    def close(self):
        self.database.close()
        self.root.destroy()


def default_data():
    executable = Path(sys.argv[0]).resolve()
    root = executable.parent if executable.suffix == ".pyz" else Path(__file__).resolve().parents[1]
    return root / "data" / "ledger.sqlite3"


def main():
    parser = argparse.ArgumentParser(description="家庭共享账本 Python 原生桌面版")
    parser.add_argument("--data", type=Path, help="SQLite 数据库文件路径")
    parser.add_argument("--demo", action="store_true", help="使用独立演示数据库")
    args = parser.parse_args()
    path = args.data or default_data()
    if args.demo and not args.data:
        path = path.with_name("demo.sqlite3")
    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    try:
        database = Database(path)
        service = Service(database)
        if args.demo:
            from .demo import seed

            user, ledger = seed(service)
        else:
            user, ledger = None, None
        application = Application(root, database, service)
        if user:
            service.login(user)
            application.select_book(ledger)
    except (LedgerError, sqlite3.Error, OSError) as error:
        messagebox.showerror("无法启动", str(error), parent=root)
        root.destroy()
        return 1
    root.deiconify()
    root.mainloop()
    return 0
