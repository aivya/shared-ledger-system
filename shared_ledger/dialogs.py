"""Modal forms for native desktop account and ledger management."""

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .domain import STATUSES, LedgerError, money
from .widgets import BG, BLUE, MUTED, Choice, button, heading, label, line


class Form(tk.Toplevel):
    def __init__(self, app, title, fields, callback):
        super().__init__(app.root)
        self.app = app
        self.callback = callback
        self.inputs = {}
        self.title(title)
        self.configure(bg=BG, padx=26, pady=20)
        self.transient(app.root)
        self.resizable(False, False)
        heading(self, title, 19)
        for key, caption, default, options in fields:
            label(self, caption).pack(anchor="w", pady=(10, 6))
            if options is not None:
                entry = Choice(self, options, default, width=38)
                entry.pack(fill="x")
            else:
                variable = tk.StringVar(value=str(default))
                entry = ttk.Entry(self, textvariable=variable, width=40)
                entry.pack(fill="x")
                entry.variable = variable
            self.inputs[key] = entry
        self.error = label(self, "", color="#bc5a5a", wraplength=370)
        self.error.pack(fill="x", pady=10)
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", pady=12)
        button(actions, "取消", self.destroy, False).pack(side="left")
        button(actions, "确认", self.submit).pack(side="right")
        self.bind("<Return>", lambda _event: self.submit())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.update_idletasks()
        self.geometry(f"+{app.root.winfo_rootx() + 90}+{app.root.winfo_rooty() + 100}")
        if self.inputs:
            first = next(iter(self.inputs.values()))
            (first.widget if isinstance(first, Choice) else first).focus_set()

    def submit(self):
        try:
            values = {key: entry.get() for key, entry in self.inputs.items()}
            self.callback(values)
        except (LedgerError, ValueError) as error:
            self.error.configure(text=str(error))
            return
        self.destroy()
        self.app.refresh()
        self.app.notify("操作成功，已保存")


class InlineForm(tk.Frame):
    """Expandable form inside the current page, without a new window or grab."""

    def __init__(self, app, parent, title, fields, callback):
        for child in parent.winfo_children():
            child.destroy()
        super().__init__(parent, bg=BG, padx=10, pady=12)
        self.app, self.callback = app, callback
        self.inputs = {}
        self.pack(fill="x")
        label(self, title, 14, BLUE, True).pack(anchor="w", pady=(0, 8))
        grid = tk.Frame(self, bg=BG)
        grid.pack(fill="x")
        for index, (key, caption, default, options) in enumerate(fields):
            cell = tk.Frame(grid, bg=BG)
            cell.grid(row=index // 2, column=index % 2, sticky="ew", padx=6, pady=4)
            grid.columnconfigure(index % 2, weight=1)
            label(cell, caption, 10).pack(anchor="w", pady=(0, 4))
            if options is not None:
                entry = Choice(cell, options, default, width=18)
            else:
                entry = ttk.Entry(cell, width=20)
                entry.insert(0, str(default))
            entry.pack(fill="x")
            self.inputs[key] = entry
        self.error = label(self, "", color="#bc5a5a", wraplength=550)
        self.error.pack(fill="x", pady=5)
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x")
        button(actions, "收起", self.collapse, False).pack(side="left")
        button(actions, "应用", self.submit).pack(side="right")
        first = next(iter(self.inputs.values()), None)
        if first:
            (first.widget if isinstance(first, Choice) else first).focus_set()

    def collapse(self):
        # Rebuild the current view so the empty host cannot retain its old height.
        # Only applied query values live on app; unsaved form input is discarded.
        position = self.app.scroll.canvas.yview()[0]
        self.app.refresh()
        self.app.root.after_idle(lambda: self.app.scroll.canvas.yview_moveto(position))

    def submit(self):
        try:
            self.callback({key: entry.get() for key, entry in self.inputs.items()})
        except (LedgerError, ValueError) as error:
            self.error.configure(text=str(error))
            return
        self.app.refresh()
        self.app.notify("操作成功，已保存")


def field(key, caption, default="", options=None):
    return key, caption, default, options


def register(app):
    def save(values):
        user = app.service.register(values["name"])
        app.service.login(user)
        app.ledger = None
        app.page = "books"

    Form(app, "注册本机用户", [field("name", "用户名")], save)


def create_book(app):
    def save(values):
        app.ledger = app.service.create_book(
            values["name"], values["currency"], values["description"]
        )
        app.page = "home"

    Form(
        app,
        "新建账本",
        [
            field("name", "账本名称", "家庭共享账本"),
            field("currency", "货币代码", "CNY"),
            field("description", "说明"),
        ],
        save,
    )


def rename(app):
    book = app.current_book()
    Form(
        app,
        "编辑账本",
        [
            field("name", "账本名称", book["name"]),
            field("description", "说明", book["description"]),
        ],
        lambda values: app.service.rename(app.ledger, values["name"], values["description"]),
    )


def invite(app):
    active = {member["user"] for member in app.service.members(app.ledger) if member["active"]}
    choices = [
        (user["id"], f"{user['name']}  #{user['id']}")
        for user in app.service.users()
        if user["id"] not in active
    ]
    if not choices:
        messagebox.showinfo("邀请成员", "没有可邀请用户，请先注册其他本机身份。", parent=app.root)
        return
    Form(
        app,
        "邀请新成员",
        [field("recipient", "受邀用户", choices[0][0], choices)],
        lambda values: app.service.invite(app.ledger, values["recipient"]),
    )


def role(app, member, anchor, show=True):
    """A native popup menu does not reserve any space in the member list."""
    previous = getattr(app, "role_menu", None)
    if previous is not None:
        previous.destroy()
    menu = tk.Menu(
        app.root,
        tearoff=False,
        bg=BG,
        fg="#22364f",
        activebackground="#e9f2ff",
        activeforeground=BLUE,
        relief="solid",
        borderwidth=1,
        font=("Microsoft YaHei UI", 11),
    )
    app.role_menu = menu
    current = tk.StringVar(master=menu, value=member["role"])
    menu.role_variable = current
    admins = sum(
        row["active"] and row["role"] == "admin" for row in app.service.members(app.ledger)
    )

    def save(value):
        menu.unpost()
        position = app.scroll.canvas.yview()[0]
        try:
            if value == "owner":
                app.service.transfer_owner(app.ledger, member["user"])
            else:
                app.service.set_role(app.ledger, member["user"], value)
        except LedgerError as error:
            current.set(member["role"])
            app.notify(str(error))
            return
        app.refresh()
        app.root.after_idle(lambda: app.scroll.canvas.yview_moveto(position))
        app.notify("成员权限已修改并保存")

    for value, caption in [
        ("admin", "设为管理员"),
        ("member", "设为普通成员"),
        ("owner", "转让所有权"),
    ]:
        blocked = value == "member" and member["role"] == "admin" and admins == 1
        menu.add_radiobutton(
            label=caption + ("（需保留一位管理员）" if blocked else ""),
            variable=current,
            value=value,
            state="disabled" if blocked else "normal",
            command=lambda selected=value: save(selected),
        )
    if show:
        anchor.update_idletasks()
        try:
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        finally:
            menu.grab_release()
    return menu


def budget(app):
    Form(
        app,
        "预算设置",
        [
            field("month", "月份 YYYY-MM", app.period),
            field("category", "类别（* 表示总预算）", "*"),
            field("amount", "预算金额"),
        ],
        lambda values: app.service.set_budget(
            app.ledger, values["month"], values["category"], values["amount"]
        ),
    )


def reason(app, title, callback):
    Form(app, title, [field("reason", "原因（必填）")], lambda values: callback(values["reason"]))


def settlement(app):
    from .domain import today

    Form(
        app,
        "发起新结算",
        [field("cutoff", "截止日期 YYYY-MM-DD", today())],
        lambda values: app.service.settle(app.ledger, values["cutoff"]),
    )


def choose_month(app, parent=None):
    from .domain import month

    def save(values):
        month(values["month"])
        app.period = values["month"]

    host = parent
    if host is None:
        host = tk.Frame(app.scroll.content, bg=BG)
        host.pack(fill="x")
    return InlineForm(app, host, "选择月份", [field("month", "月份 YYYY-MM", app.period)], save)


def filters(app, parent):
    from .domain import Query

    members = [(0, "全部成员")] + [
        (row["user"], row["name"]) for row in app.service.members(app.ledger)
    ]
    fields = [
        field(
            "kind",
            "收支类型",
            app.query.kind,
            [("", "全部类型"), ("expense", "支出"), ("income", "收入")],
        ),
        field("status", "记录状态", app.query.status, [("", "全部状态")] + list(STATUSES.items())),
        field("member", "相关成员", app.query.member, members),
        field("category", "类别（留空表示全部）", app.query.category),
        field("start", "开始日期（可留空）", app.query.start),
        field("end", "结束日期（可留空）", app.query.end),
        field("minimum", "最小金额（可留空）", app.query.minimum),
        field("maximum", "最大金额（可留空）", app.query.maximum),
        field("keyword", "名称包含", app.query.keyword),
    ]

    def save(values):
        query = Query(**values)
        app.service.records(app.ledger, query)
        app.query = query
        app.show_all_dates = True

    return InlineForm(app, parent, "组合筛选", fields, save)


def backup(app):
    name = "ledger-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".sqlite3"
    path = filedialog.asksaveasfilename(
        parent=app.root,
        title="备份账本数据库",
        initialfile=name,
        defaultextension=".sqlite3",
        filetypes=[("SQLite 数据库", "*.sqlite3")],
    )
    if path:
        app.perform(lambda: app.database.backup(Path(path)))


def record_detail(app, record):
    dialog = tk.Toplevel(app.root)
    dialog.title("收支详情")
    dialog.configure(bg=BG, padx=26, pady=20)
    dialog.transient(app.root)
    dialog.grab_set()
    heading(dialog, record["title"])
    label(dialog, money(record["amount"]), 25, BLUE, True).pack(anchor="w")
    for caption, value in [
        ("状态", STATUSES[record["status"]]),
        ("类别", record["category"]),
        ("时间", record["occurred"]),
        ("提交人", app.name(record["creator"])),
        ("实际收付款人", app.name(record["actor"])),
        ("版本", record["version"]),
    ]:
        label(dialog, f"{caption}：{value}").pack(anchor="w", pady=5)
    for allocation in record["allocations"]:
        label(
            dialog, f"{app.name(allocation['user'])}：{money(allocation['amount'])}", color=MUTED
        ).pack(anchor="w", pady=3)
    if record["corrects"]:
        label(dialog, f"更正原记录 #{record['corrects']}", color=MUTED).pack(anchor="w")
    if record["replaced_by"]:
        label(dialog, f"已被记录 #{record['replaced_by']} 替代", color=MUTED).pack(anchor="w")
    if record["reason"]:
        label(dialog, record["reason"], color=MUTED, wraplength=430).pack(anchor="w", pady=8)
    reviews = app.database.rows("SELECT * FROM reviews WHERE record=? ORDER BY id", (record["id"],))
    for review in reviews:
        result = "通过" if review["approved"] else "驳回"
        label(
            dialog,
            f"{review['reviewed']} {app.name(review['reviewer'])} {result}",
            size=10,
            color=MUTED,
        ).pack(anchor="w")
    line(dialog)
    actions = tk.Frame(dialog, bg=BG)
    actions.pack(fill="x")

    def edit():
        dialog.destroy()
        app.editor_record = record
        app.show("add", preserve_editor=True)

    def invoke(callback):
        dialog.destroy()
        app.perform(callback)

    own = record["creator"] == app.service.user
    if app.writable() and own and record["status"] in {"pending", "rejected"}:
        button(actions, "修改", edit).pack(side="left", padx=3)
        button(
            actions,
            "撤回",
            lambda: invoke(lambda: app.service.withdraw(record["id"], record["version"])),
        ).pack(side="left", padx=3)
    if app.writable() and record["status"] == "approved" and not record["replaced_by"]:
        if own or app.manager():
            button(actions, "更正", edit).pack(side="left", padx=3)
        if app.manager():

            def void():
                dialog.destroy()
                reason(
                    app,
                    "作废记录",
                    lambda value: app.service.void(record["id"], record["version"], value),
                )

            button(actions, "作废", void).pack(side="left", padx=3)
    button(actions, "关闭", dialog.destroy, False).pack(side="right")
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
