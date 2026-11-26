"""Eight native pages corresponding to the student's own UI references."""

import tkinter as tk
from dataclasses import replace

from . import dialogs
from .domain import ACTIONS, ROLES, STATUSES, Query, money
from .editor import RecordEditor
from .widgets import (
    BG,
    BLUE,
    INK,
    LINE,
    MUTED,
    ORANGE,
    PALE,
    RED,
    SOFT,
    Card,
    avatar,
    button,
    empty,
    heading,
    label,
    line,
    pair,
    progress,
)


def card(parent, color=PALE, outline=None):
    item = Card(parent, color=color, outline=outline)
    item.pack(fill="x", pady=(10, 16))
    return item.body


def section(parent, caption, action=None, action_text="查看详情 ›"):
    row = tk.Frame(parent, bg=BG)
    row.pack(fill="x", pady=(20, 12))
    label(row, caption, 20, bold=True).pack(side="left")
    if action:
        button(row, action_text, action, False).pack(side="right")
    return row


def budget_card(app, parent):
    budget = next(
        (row for row in app.service.budgets(app.ledger, app.period) if row["category"] == "*"), None
    )
    body = card(parent, SOFT)
    if not budget:
        label(body, "尚未设置总预算", color=MUTED).pack(anchor="w")
        if app.manager():
            button(body, "设置月度预算", lambda: dialogs.budget(app)).pack(fill="x", pady=(12, 0))
        return
    pair(body, "预算使用情况", f"{budget['percentage']:.1f}%", BLUE)
    progress(body, budget["percentage"])
    pair(
        body,
        f"{money(budget['used'])} / {money(budget['amount'])}",
        f"剩余 {money(budget['remaining'])}",
    )
    if budget["percentage"] >= 80:
        caption = "已超支" if budget["percentage"] > 100 else "已使用超过 80% 的月度预算"
        label(body, caption, color=ORANGE).pack(anchor="w", pady=(8, 0))


def home(app, parent):
    summary = app.service.statistics(app.ledger, app.period)
    body = card(parent)
    label(body, "本月收支概况", 17, "#637d9f", True).pack(anchor="w", pady=(4, 20))
    columns = tk.Frame(body, bg=PALE)
    columns.pack(fill="x", pady=(0, 14))
    for index, (key, caption) in enumerate([("income", "本月收入"), ("expense", "本月支出")]):
        group = tk.Frame(columns, bg=PALE)
        group.grid(row=0, column=index, sticky="ew")
        columns.columnconfigure(index, weight=1, uniform="totals")
        label(group, caption, 15, MUTED).pack(anchor="w", pady=8)
        label(group, money(summary[key]), 28, "#22364f", True).pack(anchor="w", pady=8)
    body = card(parent, SOFT)
    avatar(body, "人").pack(side="left", padx=(0, 14))
    label(body, "账本成员", 19, bold=True).pack(side="left")
    count = sum(member["active"] for member in app.service.members(app.ledger))
    button(body, f"{count} 人　›", lambda: app.show("members"), False).pack(side="right")
    section(parent, "本月预算", lambda: app.show("stats"), "预算与统计 ›")
    budget_card(app, parent)
    section(parent, "正在进行中的结算")
    pending = [row for row in app.service.settlements(app.ledger) if not row["complete"]]
    for settlement in pending:
        body = card(parent)
        label(body, settlement["cutoff"][:7] + " 结算", 18, "#415a7a", True).pack(side="left")
        button(body, "进行中　›", lambda: app.show("settlements"), False).pack(side="right")
    if not pending:
        empty(parent, "暂无进行中的结算")
    body = card(parent, BG, LINE)
    button(body, "操作日志　›", lambda: app.show("logs"), False).pack(fill="x")


def books(app, parent):
    rows = app.service.books()
    for book in rows:
        body = card(parent)
        label(body, book["name"], 20, bold=True).pack(anchor="w")
        status = " · 已关闭" if book["closed"] else ""
        status += " · 已退出" if not book["active"] else ""
        pair(body, ROLES[book["role"]] + status, book["currency"])
        button(body, "进入账本　›", lambda key=book["id"]: app.select_book(key)).pack(fill="x")
    if not rows:
        empty(parent, "还没有账本，可以新建或接受邀请")
    button(parent, "＋ 新建账本", lambda: dialogs.create_book(app)).pack(fill="x", pady=16)
    heading(parent, "收到的邀请")
    invites = [
        row
        for row in app.service.invitations()
        if row["recipient"] == app.service.user and row["status"] == "pending"
    ]
    for invite in invites:
        body = card(parent, BG, LINE)
        label(body, invite["book_name"], 17, bold=True).pack(anchor="w")
        label(body, f"{app.name(invite['sender'])} 邀请你加入账本", color=MUTED).pack(pady=12)
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        for action, caption in [("accept", "接受"), ("reject", "拒绝")]:
            button(
                row,
                caption,
                lambda key=invite["id"], value=action: app.perform(
                    lambda: app.service.respond(key, value)
                ),
            ).pack(side="left", padx=8)
    if not invites:
        empty(parent, "暂无待处理邀请")


def members(app, parent):
    if app.manager():
        button(parent, "＋ 邀请新成员", lambda: dialogs.invite(app)).pack(fill="x", pady=(12, 24))
    for member in app.service.members(app.ledger):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=12)
        avatar(row, member["name"]).pack(side="left", padx=(0, 18))
        text = member["name"] + ("（我）" if member["user"] == app.service.user else "")
        label(row, text, 18, bold=True).pack(side="left")
        caption = ROLES[member["role"]] + (" · 已退出" if not member["active"] else "")
        if (
            app.owner()
            and app.writable()
            and member["active"]
            and member["user"] != app.service.user
        ):
            role_button = button(row, caption, lambda: None)
            role_button.inner.configure(
                command=lambda value=member, anchor=role_button: dialogs.role(app, value, anchor)
            )
            role_button.pack(side="right")
        else:
            label(row, caption, 12, BLUE).pack(side="right")
        line(parent)
    for invite in app.service.invitations():
        if invite["ledger"] != app.ledger or invite["sender"] != app.service.user:
            continue
        if invite["status"] == "pending":
            row = tk.Frame(parent, bg=BG)
            row.pack(fill="x", pady=8)
            label(row, f"{invite['recipient_name']} · 待接受", color=MUTED).pack(side="left")
            button(
                row,
                "撤销邀请",
                lambda key=invite["id"]: app.perform(lambda: app.service.respond(key, "revoke")),
                False,
            ).pack(side="right")


def record_row(app, parent, record):
    row = tk.Frame(parent, bg=BG)
    row.pack(fill="x", pady=10)
    avatar(row, record["category"]).pack(side="left", padx=(0, 18))
    middle = tk.Frame(row, bg=BG)
    middle.pack(side="left", fill="x", expand=True)
    title = button(middle, record["title"], lambda: dialogs.record_detail(app, record), False)
    title.configure(font=("Microsoft YaHei UI", 17, "bold"), fg=INK, padx=0, pady=3)
    title.pack(anchor="w")
    label(middle, f"{record['category']} · {app.name(record['creator'])}提交", 11, MUTED).pack(
        anchor="w"
    )
    right = tk.Frame(row, bg=BG)
    right.pack(side="right")
    sign = "−" if record["kind"] == "expense" else "+"
    label(right, sign + money(record["amount"]), 19, bold=True).pack(anchor="e")
    color = (
        ORANGE
        if record["status"] == "pending"
        else RED
        if record["status"] in {"rejected", "voided"}
        else BLUE
    )
    caption = STATUSES[record["status"]] + (" · 已替代" if record["replaced_by"] else "")
    label(right, caption, 10, color).pack(anchor="e", pady=5)
    line(parent)


def records(app, parent):
    filters = tk.Frame(parent, bg=BG)
    filters.pack(fill="x", pady=(0, 14))
    filter_host = tk.Frame(parent, bg=BG)
    button(filters, app.period, lambda: dialogs.choose_month(app, filter_host)).pack(
        side="left", padx=(0, 8)
    )
    button(filters, "类型 / 状态 / 更多", lambda: dialogs.filters(app, filter_host)).pack(
        side="left", padx=4
    )

    def reset():
        app.query = Query()
        app.show_all_dates = False
        app.refresh()

    button(filters, "重置", reset, False).pack(side="right")
    filter_host.pack(fill="x")
    query = app.query
    if not app.show_all_dates:
        query = replace(query, start=app.period + "-01", end=app.period + "-31")
        # A lexical prefix filter avoids inventing invalid dates in short months.
        query = replace(query, end="")
    rows = app.service.records(app.ledger, query)
    if not app.show_all_dates:
        rows = [row for row in rows if row["occurred"].startswith(app.period)]
    previous = None
    for record in rows:
        if previous != record["occurred"]:
            count = sum(row["occurred"] == record["occurred"] for row in rows)
            section(parent, record["occurred"] + f"　共 {count} 笔")
            previous = record["occurred"]
        record_row(app, parent, record)
    if not rows:
        empty(parent, "没有符合条件的收支记录")


def add(app, parent):
    if not app.writable():
        empty(parent, "当前账本不可新增或编辑记录")
        return
    app.editor = RecordEditor(app, parent)


def reviews(app, parent):
    tabs = tk.Frame(parent, bg=BG)
    tabs.pack(fill="x", pady=(0, 18))

    def choose(status):
        app.review_status = status
        app.refresh()

    for status in ["pending", "approved", "rejected"]:
        caption = STATUSES[status]
        if status == app.review_status:
            caption = "● " + caption
        button(tabs, caption, lambda key=status: choose(key), False).pack(side="left", padx=8)
    rows = app.service.records(app.ledger, Query(status=app.review_status))
    section(parent, STATUSES[app.review_status] + f"列表　共 {len(rows)} 笔")
    for record in rows:
        body = card(parent, BG, LINE)
        top = tk.Frame(body, bg=BG)
        top.pack(fill="x", pady=(0, 16))
        avatar(top, record["category"]).pack(side="left", padx=(0, 14))
        label(top, record["title"], 18, bold=True).pack(side="left")
        label(top, money(record["amount"]), 21, bold=True).pack(side="right")
        pair(body, "提交人", app.name(record["creator"]))
        pair(body, "实际收付款人", app.name(record["actor"]))
        names = "、".join(app.name(share["user"]) for share in record["allocations"])
        label(body, "分摊成员　" + names, color=MUTED, wraplength=600).pack(anchor="w", pady=8)
        if record["corrects"]:
            label(body, f"更正记录 #{record['corrects']}", color=MUTED).pack(anchor="w")
        if record["reason"]:
            label(body, record["reason"], color=RED, wraplength=600).pack(anchor="w", pady=8)
        if (
            record["status"] == "pending"
            and app.manager()
            and record["creator"] != app.service.user
        ):
            actions = tk.Frame(body, bg=BG)
            actions.pack(fill="x", pady=(16, 0))

            def reject(row=record):
                dialogs.reason(
                    app,
                    "驳回记录",
                    lambda reason: app.service.review(row["id"], row["version"], False, reason),
                )

            button(actions, "驳回", reject).pack(side="left", fill="x", expand=True, padx=(0, 10))
            button(
                actions,
                "审核通过",
                lambda row=record: app.perform(
                    lambda: app.service.review(row["id"], row["version"], True)
                ),
            ).pack(side="left", fill="x", expand=True)
        elif record["creator"] == app.service.user and record["status"] == "pending":
            label(body, "不能审核自己提交的记录", color=MUTED).pack(pady=(12, 0))
    if not rows:
        empty(parent)


def stats(app, parent):
    button(parent, app.period + "　选择月份", lambda: dialogs.choose_month(app), False).pack(
        anchor="e"
    )
    summary = app.service.statistics(app.ledger, app.period)
    body = card(parent)
    label(body, "本月结余", 15, MUTED).pack(anchor="w")
    label(body, money(summary["income"] - summary["expense"]), 33, bold=True).pack(
        anchor="w", pady=14
    )
    pair(
        body, "本月收入　" + money(summary["income"]), "本月支出　" + money(summary["expense"]), INK
    )
    section(parent, "支出分类")
    body = card(parent, BG, LINE)
    for category, amount in sorted(summary["categories"].items(), key=lambda row: -row[1]):
        pair(body, category, money(amount), "#526887")
        progress(body, amount * 100 / max(summary["expense"], 1))
    if not summary["categories"]:
        empty(body, "暂无有效的已审核支出")
    section(
        parent, "月度预算", (lambda: dialogs.budget(app)) if app.manager() else None, "预算设置 ›"
    )
    budget_card(app, parent)
    for budget in app.service.budgets(app.ledger, app.period):
        if budget["category"] != "*":
            color = ORANGE if budget["percentage"] > 100 else MUTED
            pair(
                parent,
                budget["category"] + "预算",
                f"{money(budget['used'])} / {money(budget['amount'])}"
                + (" · 已超支" if budget["percentage"] > 100 else ""),
                color,
            )
    section(parent, "成员支出统计")
    for member in app.service.members(app.ledger):
        body = card(parent, SOFT)
        label(body, member["name"], 15, bold=True).pack(anchor="w")
        pair(body, "实际支付", money(summary["actual"].get(member["user"], 0)))
        pair(body, "分摊承担", money(summary["allocated"].get(member["user"], 0)))


def settlements(app, parent):
    section(parent, "进行中的结算")
    if app.manager():
        button(parent, "＋ 发起新结算", lambda: dialogs.settlement(app)).pack(fill="x", pady=12)
    rows = app.service.settlements(app.ledger)
    rows.sort(key=lambda item: (item["complete"], -item["id"]))
    for settlement in rows:
        caption = f"{settlement['cutoff']}　{settlement['state']}"
        section(parent, caption)
        for transfer in settlement["transfers"]:
            body = card(parent, BG, LINE)
            payer, payee = app.name(transfer["payer"]), app.name(transfer["payee"])
            pair(body, f"{payer} → {payee}", money(transfer["amount"]), "#344b69")
            pair(
                body,
                "付款方" + ("已确认" if transfer["payer_confirmed"] else "待确认"),
                "收款方" + ("已确认" if transfer["payee_confirmed"] else "待确认"),
                BLUE,
            )
            is_payer = app.service.user == transfer["payer"]
            is_payee = app.service.user == transfer["payee"]
            can_confirm = (is_payer and not transfer["payer_confirmed"]) or (
                is_payee and not transfer["payee_confirmed"]
            )
            if can_confirm:
                caption = "确认已付款" if is_payer else "确认已收到转账"

                def confirm(row=transfer):
                    app.confirm(
                        "确认真实线下转账",
                        "请仅在真实付款或收款后确认。程序不会实际划款。",
                        lambda: app.service.confirm(row["id"]),
                    )

                button(body, caption, confirm).pack(fill="x", pady=(14, 0))
            elif transfer["payer_confirmed"] and transfer["payee_confirmed"]:
                label(body, "双方已确认 · 转账完成", color=BLUE).pack(anchor="e", pady=10)
        if not settlement["transfers"]:
            empty(parent, "净额为零，无需转账；或没有与你相关的转账")
    if not rows:
        empty(parent, "尚未发起结算")


def logs(app, parent):
    section(parent, "操作记录")
    previous = ""
    for row in app.service.logs(app.ledger):
        if previous != row["created"][:10]:
            heading(parent, row["created"][:10], 17)
            previous = row["created"][:10]
        pair(parent, ACTIONS.get(row["action"], row["action"]), row["created"][11:], INK)
        caption = f"操作人：{row['actor_name']} · {row['details']}"
        label(parent, caption, 11, MUTED, wraplength=660, justify="left").pack(anchor="w", pady=10)
        line(parent)


def settings(app, parent):
    book = app.current_book()
    body = card(parent, SOFT)
    label(body, book["name"], 20, bold=True).pack(anchor="w")
    label(body, book["description"], color=MUTED, wraplength=620).pack(anchor="w", pady=12)
    pair(body, "默认货币", book["currency"])
    pair(body, "我的角色", ROLES[app.membership()["role"]])
    if app.owner() and app.writable():
        button(parent, "编辑账本", lambda: dialogs.rename(app)).pack(fill="x", pady=8)
        button(parent, "转让所有权（在成员管理中选择成员）", lambda: app.show("members")).pack(
            fill="x", pady=8
        )
        button(
            parent,
            "关闭账本",
            lambda: app.confirm(
                "关闭账本",
                "关闭后禁止新增及审核，仍可查看历史与确认转账。",
                lambda: app.service.close_book(app.ledger),
            ),
        ).pack(fill="x", pady=8)
    if app.writable():
        button(
            parent,
            "同意带未结费用关闭",
            lambda: app.confirm(
                "同意关闭",
                "未结费用仍保留；其他业务变更后同意票会清空。",
                lambda: app.service.vote_close(app.ledger),
            ),
        ).pack(fill="x", pady=8)
        if not app.owner():

            def leave():
                app.service.leave(app.ledger)
                app.ledger = None
                app.page = "books"

            button(
                parent,
                "退出账本",
                lambda: app.confirm(
                    "退出账本", "只有结清相关费用并处理相关待审核项后才能退出。", leave
                ),
            ).pack(fill="x", pady=8)
    button(parent, "备份 SQLite 数据库", lambda: dialogs.backup(app)).pack(fill="x", pady=8)
    button(parent, "操作日志", lambda: app.show("logs")).pack(fill="x", pady=8)


PAGES = {
    "home": home,
    "books": books,
    "members": members,
    "records": records,
    "add": add,
    "reviews": reviews,
    "stats": stats,
    "settlements": settlements,
    "logs": logs,
    "settings": settings,
}
