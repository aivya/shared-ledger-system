"""Native record editor with equal/custom allocations and live preview."""

import tkinter as tk
import uuid
from tkinter import messagebox, ttk

from .domain import Draft, LedgerError, allocate, amount_text, cents, day, money, text, today
from .widgets import (
    BG,
    BLUE,
    FONT,
    INK,
    MUTED,
    PALE,
    SOFT,
    Card,
    Choice,
    avatar,
    button,
    heading,
    label,
    line,
)


class RecordEditor:
    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.original = app.editor_record
        self.variables = {}
        self.participants = {}
        self.shares = {}
        self.share_entries = {}
        self.errors = {}
        self.inputs = {}
        self.submitted = False
        self.request_key = uuid.uuid4().hex
        self.build()

    def variable(self, key, default):
        result = tk.StringVar(value=default)
        self.variables[key] = result
        return result

    def build(self):
        record = self.original
        self.kind = self.variable("kind", record["kind"] if record else "expense")
        mode = "equal"
        if record:
            saved = {row["user"]: row["amount"] for row in record["allocations"]}
            equal = allocate(record["amount"], list(saved), record["kind"])
            if any(saved[item.user] != item.amount for item in equal):
                mode = "custom"
        self.mode = self.variable("mode", mode)
        tabs = tk.Frame(self.parent, bg=SOFT, padx=8, pady=8)
        tabs.pack(fill="x", pady=(0, 20))
        for value, caption in [("expense", "支出"), ("income", "收入")]:
            tk.Radiobutton(
                tabs,
                text=caption,
                variable=self.kind,
                value=value,
                indicatoron=False,
                relief="flat",
                bd=0,
                bg=SOFT,
                selectcolor="#dceaff",
                activebackground=PALE,
                fg=BLUE,
                font=(FONT, 18, "bold"),
                pady=14,
            ).pack(side="left", fill="x", expand=True)
        surface = Card(self.parent)
        surface.pack(fill="x", pady=(0, 22))
        amount = self.variable("amount", amount_text(record["amount"]) if record else "")
        row = tk.Frame(surface.body, bg=PALE)
        row.pack(fill="x")
        label(row, "¥", 35, "#22364f", True).pack(side="left")
        amount_entry = tk.Entry(
            row,
            textvariable=amount,
            bg=PALE,
            fg="#22364f",
            relief="flat",
            font=(FONT, 38, "bold"),
            width=12,
        )
        amount_entry.pack(side="left", fill="x", expand=True)
        self.inputs["amount"] = amount_entry
        self.error_label("amount", surface.body)
        self.field("title", "名称", record["title"] if record else "")
        self.field(
            "category",
            "类别",
            record["category"] if record else "餐饮",
            ["餐饮", "购物", "交通", "住房", "娱乐", "收入", "其他"],
        )
        self.field("occurred", "时间 YYYY-MM-DD", record["occurred"] if record else today())
        members = app_members = self.app.service.members(self.app.ledger)
        historical = set()
        if record and record["status"] == "approved":
            historical = {share["user"] for share in record["allocations"]} | {record["actor"]}
        members = [
            member for member in app_members if member["active"] or member["user"] in historical
        ]
        actor_group = tk.Frame(self.parent, bg=BG)
        actor_group.pack(fill="x")
        actor_row = tk.Frame(actor_group, bg=BG)
        actor_row.pack(fill="x", pady=10)
        label(actor_row, "实际收付款人", 13, bold=True).pack(side="left")
        self.actor = Choice(
            actor_row,
            [(member["user"], member["name"]) for member in members],
            record["actor"] if record else self.app.service.user,
        )
        self.actor.pack(side="right")
        self.inputs["actor"] = self.actor.widget
        self.error_label("actor", actor_group)
        line(self.parent)
        heading(self.parent, "分摊设置")
        modes = tk.Frame(self.parent, bg=BG)
        modes.pack(fill="x", pady=(0, 16))
        for value, caption in [("equal", "平均分摊"), ("custom", "自定义分摊")]:
            tk.Radiobutton(
                modes,
                text=caption,
                variable=self.mode,
                value=value,
                indicatoron=False,
                relief="flat",
                bg=SOFT,
                bd=0,
                selectcolor=PALE,
                fg=BLUE,
                padx=18,
                pady=12,
            ).pack(side="left", padx=(0, 12))
        people = tk.Frame(self.parent, bg=BG)
        people.pack(fill="x")
        for index, member in enumerate(members):
            uid = member["user"]
            chosen = not record or any(item["user"] == uid for item in record["allocations"])
            selected = tk.BooleanVar(value=chosen)
            self.participants[uid] = selected
            card = Card(people, color=SOFT, outline="#dce6f5", padding=12)
            card.grid(row=index // 4, column=index % 4, sticky="nsew", padx=5, pady=6)
            people.columnconfigure(index % 4, weight=1, uniform="member")
            avatar(card.body, member["name"]).pack(pady=(0, 8))
            tk.Checkbutton(
                card.body,
                text=member["name"],
                variable=selected,
                bg=SOFT,
                activebackground=SOFT,
                fg=INK,
                wraplength=100,
            ).pack(anchor="center")
            previous = (
                next((item["amount"] for item in record["allocations"] if item["user"] == uid), 0)
                if record
                else 0
            )
            share = tk.StringVar(value=amount_text(previous) if record else "")
            self.shares[uid] = share
            entry = ttk.Entry(card.body, textvariable=share, width=10)
            self.share_entries[uid] = entry
            self.inputs[f"share-{uid}"] = entry
            self.error_label(f"share-{uid}", card.body, wraplength=100)
            selected.trace_add("write", self.preview)
            share.trace_add("write", self.preview)
        self.preview_card = Card(self.parent, color=SOFT, padding=18)
        self.preview_card.pack(fill="x", pady=18)
        self.preview_label = label(
            self.preview_card.body, "", 11, MUTED, wraplength=600, justify="left"
        )
        self.preview_label.pack(fill="x")
        # A separate row keeps the group error beside the member selection.
        self.error = self.error_label("allocations", self.preview_card.body)
        button(self.parent, "提交记录", self.submit).pack(fill="x", pady=(8, 28))
        for variable in self.variables.values():
            variable.trace_add("write", self.preview)
        self.preview()

    def field(self, key, caption, default, choices=None):
        group = tk.Frame(self.parent, bg=BG)
        group.pack(fill="x")
        row = tk.Frame(group, bg=BG)
        row.pack(fill="x", pady=10)
        label(row, caption, 13, bold=True).pack(side="left")
        variable = self.variable(key, default)
        if choices:
            widget = ttk.Combobox(row, textvariable=variable, values=choices, width=25)
        else:
            widget = ttk.Entry(row, textvariable=variable, width=27, style="Field.TEntry")
        widget.pack(side="right")
        self.inputs[key] = widget
        self.error_label(key, group)
        line(self.parent)

    def preview(self, *_args):
        if not hasattr(self, "preview_label"):
            return
        for entry in self.share_entries.values():
            if self.mode.get() == "custom":
                entry.pack(fill="x", pady=8)
            else:
                entry.pack_forget()
        self.validate()
        ids = tuple(uid for uid, value in self.participants.items() if value.get())
        try:
            amount = cents(self.variables["amount"].get())
            allocations = allocate(
                amount,
                ids,
                self.kind.get(),
                self.mode.get(),
                {uid: self.shares[uid].get() for uid in ids},
            )
            if self.mode.get() == "custom":
                message = f"已选择 {len(ids)} 位成员 · 自定义金额合计 {money(amount)}"
            elif self.kind.get() == "expense":
                message = (
                    f"已选择 {len(ids)} 位成员 · 每人 {money(allocations[0].amount)}。"
                    "向上取整的尾差归实际付款人，原始金额保持不变。"
                )
            else:
                message = f"已选择 {len(ids)} 位成员 · 收入尾分按用户 ID 升序分配，总额保持一致。"
            self.preview_label.configure(text=message, fg=MUTED)
        except LedgerError:
            self.preview_label.configure(text="请完善上方金额及分摊设置", fg=MUTED)

    def error_label(self, key, parent, wraplength=600):
        widget = label(parent, "", color="#be6262", wraplength=wraplength, justify="left")
        self.errors[key] = widget
        return widget

    def validate(self):
        problems = {}
        amount = None
        checks = {
            "amount": lambda value: cents(value),
            "title": lambda value: text(value, "名称", 100),
            "category": lambda value: text(value, "类别", 40),
            "occurred": day,
        }
        for key, check in checks.items():
            value = self.variables[key].get()
            try:
                result = check(value)
                if key == "amount":
                    amount = result
            except LedgerError as error:
                if self.submitted or value:
                    problems[key] = str(error)
        if self.actor.get() is None:
            problems["actor"] = "请选择实际收付款人"
        ids = tuple(uid for uid, variable in self.participants.items() if variable.get())
        if not ids:
            problems["allocations"] = "请至少选择一位参与成员"
        if self.mode.get() == "custom":
            for uid in ids:
                value = self.shares[uid].get()
                try:
                    cents(value, allow_zero=True)
                except LedgerError as error:
                    if self.submitted or value:
                        problems[f"share-{uid}"] = str(error)
            if amount is not None and not any(key.startswith("share-") for key in problems):
                try:
                    allocate(
                        amount,
                        ids,
                        self.kind.get(),
                        "custom",
                        {uid: self.shares[uid].get() for uid in ids},
                    )
                except LedgerError as error:
                    if self.submitted or all(self.shares[uid].get() for uid in ids):
                        problems["allocations"] = str(error)
        for key, widget in self.errors.items():
            widget.configure(text=problems.get(key, ""))
            if key in problems:
                widget.pack(fill="x", pady=(4, 6))
            else:
                widget.pack_forget()
        return problems

    def reveal(self, key):
        widget = self.inputs.get(key, self.errors[key])
        widget.focus_set()
        self.parent.update_idletasks()
        canvas = self.app.scroll.canvas
        offset = widget.winfo_rooty() - self.parent.winfo_rooty()
        canvas.yview_moveto(max(0, offset - 50) / max(self.parent.winfo_height(), 1))

    def draft(self):
        ids = tuple(uid for uid, variable in self.participants.items() if variable.get())
        return Draft(
            kind=self.kind.get(),
            amount=self.variables["amount"].get(),
            title=self.variables["title"].get(),
            category=self.variables["category"].get(),
            occurred=self.variables["occurred"].get(),
            actor=self.actor.get(),
            participants=ids,
            mode=self.mode.get(),
            shares={uid: self.shares[uid].get() for uid in ids},
        )

    def submit(self):
        self.submitted = True
        problems = self.validate()
        if problems:
            self.reveal(next(iter(problems)))
            return
        try:
            record = self.original
            if record and record["status"] != "approved":
                self.app.service.edit(record["id"], record["version"], self.draft())
            else:
                self.app.service.submit(
                    self.app.ledger,
                    self.draft(),
                    self.request_key,
                    record["id"] if record else None,
                )
        except LedgerError as error:
            messagebox.showerror("操作未完成", str(error), parent=self.app.root)
            return
        self.app.editor_record = None
        self.app.show("records")
        self.app.notify("提交成功，等待其他管理员审核")
