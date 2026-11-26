"""UML value objects, exact monetary arithmetic and input contracts."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

MAX_CENTS = 100_000_000_000
ROLES = {"owner": "所有者", "admin": "管理员", "member": "普通成员"}
STATUSES = {
    "pending": "待审核",
    "approved": "已审核",
    "rejected": "已驳回",
    "withdrawn": "已撤回",
    "voided": "已作废",
}
KINDS = {"expense": "支出", "income": "收入"}
ACTIONS = {
    "create": "创建账本",
    "rename": "编辑账本",
    "invite": "邀请账本成员",
    "accept": "接受邀请",
    "reject-invite": "拒绝邀请",
    "revoke": "撤销邀请",
    "role": "调整成员权限",
    "owner": "转让所有权",
    "leave": "退出账本",
    "vote-close": "同意关闭账本",
    "close": "关闭账本",
    "submit": "新增收支记录",
    "correct": "提交更正记录",
    "edit": "修改并重新提交",
    "withdraw": "撤回收支记录",
    "approve": "审核通过收支记录",
    "reject": "驳回收支记录",
    "void": "作废收支记录",
    "budget": "设置预算",
    "settle": "发起成员结算",
    "confirm": "确认转账",
}


class LedgerError(ValueError):
    """An expected business failure that can be shown directly in the UI."""


def require(condition, message):
    if not condition:
        raise LedgerError(message)


def text(value, label, maximum=200, optional=False):
    require(isinstance(value, str), f"{label}必须是文字")
    require(not any(ord(char) < 32 for char in value), f"{label}不能包含控制字符")
    value = value.strip()
    require(optional or bool(value), f"请填写{label}")
    require(len(value) <= maximum, f"{label}不能超过 {maximum} 个字符")
    return value


def cents(value, allow_zero=False):
    """Parse decimal text, deliberately refusing exponent and float syntax."""
    value = str(value).strip()
    require(bool(re.fullmatch(r"\d+(?:\.\d{1,2})?", value)), "金额应为非负数字，最多两位小数")
    require(len(value) <= 16, "金额过大")
    result = int(Decimal(value) * 100)
    require(0 <= result <= MAX_CENTS, "金额超过单笔十亿元上限")
    require(allow_zero or result > 0, "金额必须大于零")
    return result


def money(value, symbol=True):
    sign = "-" if value < 0 else ""
    value = abs(value)
    return f"{sign}{'¥' if symbol else ''}{value // 100:,}.{value % 100:02d}"


def amount_text(value):
    return f"{value // 100}.{value % 100:02d}"


def day(value, future=False):
    require(
        isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)),
        "日期格式应为 YYYY-MM-DD",
    )
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise LedgerError("日期不存在") from error
    require(future or parsed <= date.today(), "日期不能晚于今天")
    return value


def month(value):
    require(
        isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}", value)), "月份格式应为 YYYY-MM"
    )
    day(value + "-01", future=True)
    return value


def now():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def today():
    return date.today().isoformat()


@dataclass(frozen=True)
class Allocation:
    user: int
    amount: int = 0


@dataclass(frozen=True)
class Draft:
    kind: str
    amount: str
    title: str
    category: str
    occurred: str
    actor: int
    participants: tuple
    mode: str = "equal"
    shares: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Query:
    category: str = ""
    member: int = 0
    start: str = ""
    end: str = ""
    minimum: str = ""
    maximum: str = ""
    status: str = ""
    kind: str = ""
    keyword: str = ""


def allocate(total, participants, kind, mode="equal", shares=None):
    require(kind in KINDS, "请选择收入或支出")
    require(mode in {"equal", "custom"}, "请选择平均或自定义分摊")
    require(bool(participants), "请至少选择一位参与成员")
    require(len(set(participants)) == len(participants), "参与成员不能重复")
    ids = sorted(participants)
    if mode == "custom":
        shares = shares or {}
        require(set(shares) == set(ids), "每位参与成员都需要填写金额")
        result = [Allocation(uid, cents(shares[uid], allow_zero=True)) for uid in ids]
        require(sum(item.amount for item in result) == total, "自定义分摊合计必须等于总金额")
        return result
    if kind == "expense":
        return [Allocation(uid, (total + len(ids) - 1) // len(ids)) for uid in ids]
    base, remainder = divmod(total, len(ids))
    return [Allocation(uid, base + int(index < remainder)) for index, uid in enumerate(ids)]


def balances(record):
    """Positive balances receive money; expense rounding excess goes to payer."""
    result = {}
    direction = 1 if record["kind"] == "expense" else -1
    shares = record["allocations"]
    for share in shares:
        uid = share["user"]
        result[uid] = result.get(uid, 0) - direction * share["amount"]
    actual = sum(item["amount"] for item in shares)
    result[record["actor"]] = result.get(record["actor"], 0) + direction * actual
    require(sum(result.values()) == 0, "内部错误：分摊未保持收支平衡")
    return {uid: value for uid, value in result.items() if value}


def transfer_plan(net):
    """Deterministic greedy settlement; every cent is conserved."""
    require(sum(net.values()) == 0, "结算净额不平衡")
    debtors = [[uid, -amount] for uid, amount in sorted(net.items()) if amount < 0]
    creditors = [[uid, amount] for uid, amount in sorted(net.items()) if amount > 0]
    result = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        amount = min(debtors[i][1], creditors[j][1])
        result.append((debtors[i][0], creditors[j][0], amount))
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if not debtors[i][1]:
            i += 1
        if not creditors[j][1]:
            j += 1
    return result
