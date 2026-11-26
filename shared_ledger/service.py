"""Application services: permissions and money rules independent of Tkinter."""

import json
import sqlite3
import uuid
from functools import wraps

from .domain import (
    Draft,
    LedgerError,
    Query,
    allocate,
    balances,
    cents,
    day,
    month,
    now,
    require,
    text,
    today,
    transfer_plan,
)


def command(method):
    """Serialize commands and roll back data, logs and receipts together."""

    @wraps(method)
    def wrapped(self, *args, **kwargs):
        try:
            with self.db.atomic():
                return method(self, *args, **kwargs)
        except sqlite3.IntegrityError as error:
            raise LedgerError("数据约束冲突，请刷新后重试；名称或请求可能重复") from error
        except sqlite3.OperationalError as error:
            raise LedgerError("数据库暂时不可用或被占用，请稍后重试") from error

    return wrapped


class Service:
    def __init__(self, database, user=0):
        self.db = database
        self.user = user
        if user:
            self.login(user)

    def login(self, user):
        require(self.db.one("SELECT id FROM users WHERE id=?", (user,)), "用户不存在")
        self.user = user
        # Apply the two-person rule to existing ledgers when an identity signs in.
        with self.db.atomic():
            for row in self.db.rows(
                "SELECT ledger FROM members WHERE user=? AND active=1", (user,)
            ):
                self.ensure_two_person_admin(row["ledger"])

    def signed_in(self):
        require(self.user != 0, "请先选择本机用户身份")

    def access(self, ledger, active=True):
        self.signed_in()
        membership = self.db.one(
            "SELECT * FROM members WHERE ledger=? AND user=?", (ledger, self.user)
        )
        require(membership is not None, "你没有访问这个账本的权限")
        require(not active or membership["active"], "你已经退出账本，只能查看历史")
        return membership

    def book(self, ledger):
        result = self.db.one("SELECT * FROM ledgers WHERE id=?", (ledger,))
        require(result is not None, "账本不存在")
        return result

    def open_book(self, ledger):
        self.access(ledger)
        require(not self.book(ledger)["closed"], "账本已关闭，只能查看历史和确认既有转账")

    def manager(self, ledger):
        member = self.access(ledger)
        require(member["role"] in {"owner", "admin"}, "这项操作需要所有者或管理员权限")

    def owner(self, ledger):
        require(self.access(ledger)["role"] == "owner", "只有账本所有者可以执行这项操作")

    def member(self, ledger, user, active=True):
        result = self.db.one("SELECT * FROM members WHERE ledger=? AND user=?", (ledger, user))
        require(result is not None and (not active or result["active"]), "请选择账本中的有效成员")
        return result

    def log(self, ledger, action, details="", record=None, clear_votes=True):
        self.db.insert(
            "logs",
            {
                "ledger": ledger,
                "actor": self.user,
                "record": record,
                "action": action,
                "details": details,
                "created": now(),
            },
        )
        if clear_votes:
            self.db.execute("DELETE FROM close_votes WHERE ledger=?", (ledger,))

    @command
    def register(self, name):
        name = text(name, "用户名", 40)
        require(not self.db.one("SELECT id FROM users WHERE name=?", (name,)), "用户名已存在")
        return self.db.insert("users", {"name": name, "created": now()})

    def users(self):
        return self.db.rows("SELECT id,name FROM users ORDER BY id")

    def books(self):
        self.signed_in()
        return self.db.rows(
            """SELECT l.*,m.role,m.active FROM ledgers l JOIN members m
                              ON m.ledger=l.id WHERE m.user=? ORDER BY l.id""",
            (self.user,),
        )

    @command
    def create_book(self, name, currency="CNY", description=""):
        self.signed_in()
        name = text(name, "账本名称", 60)
        currency = text(currency, "货币代码", 3).upper()
        require(
            len(currency) == 3 and currency.isascii() and currency.isalpha(),
            "货币代码应为三个英文字母，例如 CNY",
        )
        description = text(description, "说明", optional=True)
        ledger = self.db.insert(
            "ledgers", {"name": name, "currency": currency, "description": description}
        )
        self.db.insert(
            "members", {"ledger": ledger, "user": self.user, "role": "owner", "joined": now()}
        )
        self.log(ledger, "create", name)
        return ledger

    @command
    def rename(self, ledger, name, description):
        self.open_book(ledger)
        self.owner(ledger)
        name = text(name, "账本名称", 60)
        description = text(description, "说明", optional=True)
        self.db.execute(
            "UPDATE ledgers SET name=?,description=? WHERE id=?", (name, description, ledger)
        )
        self.log(ledger, "rename", name)

    def members(self, ledger):
        self.access(ledger, active=False)
        return self.db.rows(
            """SELECT m.*,u.name FROM members m JOIN users u ON m.user=u.id
                              WHERE ledger=? ORDER BY m.user""",
            (ledger,),
        )

    @command
    def invite(self, ledger, recipient):
        self.open_book(ledger)
        self.manager(ledger)
        require(self.db.one("SELECT id FROM users WHERE id=?", (recipient,)), "受邀用户尚未注册")
        existing = self.db.one(
            "SELECT active FROM members WHERE ledger=? AND user=?", (ledger, recipient)
        )
        require(not existing or not existing["active"], "对方已经是账本成员")
        require(
            not self.db.one(
                """SELECT id FROM invitations WHERE ledger=? AND recipient=?
                                  AND status='pending' """,
                (ledger, recipient),
            ),
            "已有待响应邀请",
        )
        result = self.db.insert(
            "invitations",
            {
                "ledger": ledger,
                "sender": self.user,
                "recipient": recipient,
                "status": "pending",
                "created": now(),
            },
        )
        self.log(ledger, "invite", f"邀请用户 #{recipient}")
        return result

    def invitations(self):
        self.signed_in()
        return self.db.rows(
            """SELECT i.*,l.name AS book_name,u.name AS recipient_name
                              FROM invitations i JOIN ledgers l ON i.ledger=l.id
                              JOIN users u ON i.recipient=u.id
                              WHERE i.recipient=? OR i.sender=? ORDER BY i.id DESC""",
            (self.user, self.user),
        )

    @command
    def respond(self, invitation, action):
        self.signed_in()
        invite = self.db.one("SELECT * FROM invitations WHERE id=?", (invitation,))
        require(invite is not None and invite["status"] == "pending", "邀请不存在或已处理")
        ledger = invite["ledger"]
        require(not self.book(ledger)["closed"], "账本已关闭")
        require(action in {"accept", "reject", "revoke"}, "邀请操作无效")
        if action == "revoke":
            self.manager(ledger)
            status = "revoked"
        else:
            require(invite["recipient"] == self.user, "只有受邀人可以响应邀请")
            status = "accepted" if action == "accept" else "rejected"
        if action == "accept":
            existing = self.db.one(
                "SELECT * FROM members WHERE ledger=? AND user=?", (ledger, self.user)
            )
            require(not existing or not existing["active"], "你已经加入这个账本")
            self.db.execute(
                """INSERT INTO members(ledger,user,role,active,joined)
                               VALUES(?,?,'member',1,?) ON CONFLICT(ledger,user)
                               DO UPDATE SET active=1,role='member',joined=excluded.joined""",
                (ledger, self.user, now()),
            )
        self.db.execute("UPDATE invitations SET status=? WHERE id=?", (status, invitation))
        if action == "accept":
            self.ensure_two_person_admin(ledger)
        self.log(ledger, "reject-invite" if action == "reject" else action, f"邀请 #{invitation}")

    def ensure_two_person_admin(self, ledger):
        active = self.db.rows("SELECT * FROM members WHERE ledger=? AND active=1", (ledger,))
        if len(active) == 2:
            for member in active:
                if member["role"] == "member":
                    self.db.execute(
                        "UPDATE members SET role='admin' WHERE ledger=? AND user=?",
                        (ledger, member["user"]),
                    )
                    self.log(ledger, "role", f"两人账本自动设置管理员 #{member['user']}")

    @command
    def set_role(self, ledger, user, role):
        self.open_book(ledger)
        self.owner(ledger)
        target = self.member(ledger, user)
        require(target["role"] != "owner", "不能直接修改所有者角色")
        require(role in {"admin", "member"}, "角色无效")
        if target["role"] == "admin" and role == "member":
            count = self.db.one(
                "SELECT COUNT(*) AS count FROM members WHERE ledger=? "
                "AND active=1 AND role='admin'",
                (ledger,),
            )["count"]
            require(count > 1, "不能将唯一管理员设为普通成员，请先指定另一位管理员")
        self.db.execute("UPDATE members SET role=? WHERE ledger=? AND user=?", (role, ledger, user))
        self.log(ledger, "role", f"用户 #{user} → {role}")

    @command
    def transfer_owner(self, ledger, user):
        self.open_book(ledger)
        self.owner(ledger)
        self.member(ledger, user)
        require(user != self.user, "请选择其他成员")
        self.db.execute(
            "UPDATE members SET role='admin' WHERE ledger=? AND user=?", (ledger, self.user)
        )
        self.db.execute("UPDATE members SET role='owner' WHERE ledger=? AND user=?", (ledger, user))
        self.log(ledger, "owner", f"新所有者 #{user}")

    def raw_record(self, record):
        result = self.db.one("SELECT * FROM records WHERE id=?", (record,))
        require(result is not None, "收支记录不存在")
        result["allocations"] = self.db.rows(
            "SELECT user,amount FROM allocations WHERE record=? ORDER BY user", (record,)
        )
        return result

    def record(self, record):
        result = self.raw_record(record)
        self.access(result["ledger"], active=False)
        return result

    def version(self, record, version):
        require(record["version"] == version, "记录已变化，请刷新后重新操作")

    def draft_values(self, ledger, draft, original=None):
        require(isinstance(draft, Draft), "收支输入格式不正确")
        amount = cents(draft.amount)
        self.member(ledger, draft.actor, active=False)
        historical = set()
        if original:
            historical = {a["user"] for a in original["allocations"]} | {original["actor"]}
        for uid in set(draft.participants) | {draft.actor}:
            self.member(ledger, uid, active=uid not in historical)
        allocations = allocate(amount, draft.participants, draft.kind, draft.mode, draft.shares)
        values = {
            "kind": draft.kind,
            "amount": amount,
            "title": text(draft.title, "名称", 100),
            "category": text(draft.category, "类别", 40),
            "occurred": day(draft.occurred),
            "actor": draft.actor,
        }
        return values, allocations

    def save_allocations(self, record, allocations):
        self.db.execute("DELETE FROM allocations WHERE record=?", (record,))
        for item in allocations:
            self.db.insert(
                "allocations", {"record": record, "user": item.user, "amount": item.amount}
            )

    @command
    def submit(self, ledger, draft, request_key=None, corrects=None):
        self.open_book(ledger)
        key = text(request_key or uuid.uuid4().hex, "请求标识", 100)
        receipt = self.db.one(
            "SELECT id FROM records WHERE ledger=? AND creator=? AND request_key=?",
            (ledger, self.user, key),
        )
        if receipt:
            return receipt["id"]
        original = None
        if corrects:
            original = self.raw_record(corrects)
            require(original["ledger"] == ledger, "不能更正其他账本的记录")
            require(
                original["status"] == "approved" and not original["replaced_by"],
                "只能更正当前有效的已审核记录",
            )
            require(
                original["creator"] == self.user
                or self.access(ledger)["role"] in {"owner", "admin"},
                "只能更正本人记录或由管理员更正",
            )
        values, allocations = self.draft_values(ledger, draft, original)
        values.update(
            {
                "ledger": ledger,
                "creator": self.user,
                "status": "pending",
                "corrects": corrects,
                "request_key": key,
            }
        )
        result = self.db.insert("records", values)
        self.save_allocations(result, allocations)
        self.log(ledger, "correct" if corrects else "submit", values["title"], result)
        return result

    @command
    def edit(self, record, version, draft):
        current = self.record(record)
        self.open_book(current["ledger"])
        self.version(current, version)
        require(current["creator"] == self.user, "只有提交人可以修改记录")
        require(current["status"] in {"pending", "rejected"}, "已审核记录请通过更正处理")
        original = self.raw_record(current["corrects"]) if current["corrects"] else None
        values, allocations = self.draft_values(current["ledger"], draft, original)
        assignments = ",".join(f"{key}=?" for key in values)
        self.db.execute(
            f"UPDATE records SET {assignments},status='pending',reason='',"
            "version=version+1 WHERE id=?",
            (*values.values(), record),
        )
        self.save_allocations(record, allocations)
        self.log(current["ledger"], "edit", values["title"], record)

    @command
    def withdraw(self, record, version):
        current = self.record(record)
        self.open_book(current["ledger"])
        self.version(current, version)
        require(current["creator"] == self.user, "只有提交人可以撤回记录")
        require(current["status"] in {"pending", "rejected"}, "当前状态不能撤回")
        self.db.execute(
            "UPDATE records SET status='withdrawn',version=version+1 WHERE id=?", (record,)
        )
        self.log(current["ledger"], "withdraw", current["title"], record)

    def post(self, record, net, occurred):
        require(sum(net.values()) == 0, "内部错误：流水金额不平衡")
        self.db.insert(
            "postings",
            {
                "ledger": record["ledger"],
                "record": record["id"],
                "occurred": occurred,
                "balances": json.dumps(net),
            },
        )

    def adjustment_date(self, record):
        frozen = self.db.one(
            "SELECT id FROM postings WHERE record=? AND settlement IS NOT NULL", (record["id"],)
        )
        return today() if frozen else record["occurred"]

    @command
    def review(self, record, version, approve, reason=""):
        current = self.record(record)
        ledger = current["ledger"]
        self.open_book(ledger)
        self.manager(ledger)
        self.version(current, version)
        require(current["creator"] != self.user, "不能审核自己提交的记录")
        require(current["status"] == "pending", "只能审核待审核记录")
        reason = text(reason, "审核原因", optional=approve)
        if approve:
            posting_date = current["occurred"]
            if current["corrects"]:
                original = self.raw_record(current["corrects"])
                require(
                    original["status"] == "approved" and not original["replaced_by"],
                    "原记录已被更正或作废，不能批准这个更正",
                )
                frozen = self.db.one(
                    "SELECT id FROM postings WHERE record=? AND settlement IS NOT NULL",
                    (original["id"],),
                )
                if frozen:
                    posting_date = today()
                self.post(
                    original,
                    {uid: -amount for uid, amount in balances(original).items()},
                    self.adjustment_date(original),
                )
                self.db.execute(
                    "UPDATE records SET replaced_by=?,version=version+1 WHERE id=?",
                    (record, original["id"]),
                )
            self.post(
                current,
                balances(current),
                posting_date,
            )
        self.db.execute(
            "UPDATE records SET status=?,reason=?,version=version+1 WHERE id=?",
            ("approved" if approve else "rejected", reason, record),
        )
        self.db.insert(
            "reviews",
            {
                "record": record,
                "reviewer": self.user,
                "approved": int(approve),
                "reason": reason,
                "reviewed": now(),
            },
        )
        self.log(
            ledger, "approve" if approve else "reject", current["title"] + " " + reason, record
        )

    @command
    def void(self, record, version, reason):
        current = self.record(record)
        self.open_book(current["ledger"])
        self.manager(current["ledger"])
        self.version(current, version)
        require(
            current["status"] == "approved" and not current["replaced_by"],
            "只能作废当前有效的已审核记录",
        )
        reason = text(reason, "作废原因")
        self.post(
            current,
            {uid: -value for uid, value in balances(current).items()},
            self.adjustment_date(current),
        )
        self.db.execute(
            "UPDATE records SET status='voided',reason=?,version=version+1 WHERE id=?",
            (reason, record),
        )
        self.log(current["ledger"], "void", current["title"] + " " + reason, record)

    def records(self, ledger, query=None):
        self.access(ledger, active=False)
        query = query or Query()
        clauses, values = ["r.ledger=?"], [ledger]
        for key, value in [
            ("category", query.category),
            ("status", query.status),
            ("kind", query.kind),
        ]:
            if value:
                clauses.append(f"r.{key}=?")
                values.append(value)
        if query.start:
            clauses.append("r.occurred>=?")
            values.append(day(query.start, future=True))
        if query.end:
            clauses.append("r.occurred<=?")
            values.append(day(query.end, future=True))
        require(
            not query.start or not query.end or query.start <= query.end, "开始日期不能晚于结束日期"
        )
        low = cents(query.minimum, allow_zero=True) if query.minimum else None
        high = cents(query.maximum, allow_zero=True) if query.maximum else None
        require(low is None or high is None or low <= high, "最小金额不能大于最大金额")
        for operator, value in [(">=", low), ("<=", high)]:
            if value is not None:
                clauses.append(f"r.amount{operator}?")
                values.append(value)
        if query.member:
            clauses.append(
                "(r.actor=? OR r.creator=? OR EXISTS "
                "(SELECT 1 FROM allocations a WHERE a.record=r.id AND a.user=?))"
            )
            values.extend([query.member] * 3)
        if query.keyword:
            clauses.append("instr(r.title,?)>0")
            values.append(query.keyword)
        sql = "SELECT r.id FROM records r WHERE " + " AND ".join(clauses)
        return [
            self.raw_record(row["id"])
            for row in self.db.rows(sql + " ORDER BY r.occurred DESC,r.id DESC", values)
        ]

    def statistics(self, ledger, period=""):
        if period:
            month(period)
        rows = [
            record
            for record in self.records(ledger)
            if record["status"] == "approved"
            and not record["replaced_by"]
            and (not period or record["occurred"].startswith(period))
        ]
        result = {"income": 0, "expense": 0, "categories": {}, "actual": {}, "allocated": {}}
        for record in rows:
            kind, amount = record["kind"], record["amount"]
            result[kind] += amount
            if kind == "expense":
                category = record["category"]
                result["categories"][category] = result["categories"].get(category, 0) + amount
                uid = record["actor"]
                result["actual"][uid] = result["actual"].get(uid, 0) + amount
                for share in record["allocations"]:
                    uid = share["user"]
                    result["allocated"][uid] = result["allocated"].get(uid, 0) + share["amount"]
        return result

    @command
    def set_budget(self, ledger, period, category, amount):
        self.open_book(ledger)
        self.manager(ledger)
        month(period)
        category = text(category, "预算类别", 40)
        amount = cents(amount)
        self.db.execute(
            """INSERT INTO budgets(ledger,month,category,amount) VALUES(?,?,?,?)
                           ON CONFLICT(ledger,month,category) DO UPDATE SET amount=excluded.amount""",
            (ledger, period, category, amount),
        )
        self.log(ledger, "budget", f"{period} {category} {amount / 100:.2f}")

    def budgets(self, ledger, period):
        summary = self.statistics(ledger, period)
        result = self.db.rows(
            "SELECT * FROM budgets WHERE ledger=? AND month=? ORDER BY category", (ledger, period)
        )
        for budget in result:
            used = (
                summary["expense"]
                if budget["category"] == "*"
                else summary["categories"].get(budget["category"], 0)
            )
            budget.update(
                {
                    "used": used,
                    "percentage": used * 100 / budget["amount"],
                    "remaining": budget["amount"] - used,
                }
            )
        return result

    def postings(self, ledger, unsettled=False):
        self.access(ledger, active=False)
        sql = "SELECT * FROM postings WHERE ledger=?"
        if unsettled:
            sql += " AND settlement IS NULL"
        return self.db.rows(sql, (ledger,))

    @command
    def settle(self, ledger, cutoff):
        self.open_book(ledger)
        self.manager(ledger)
        day(cutoff)
        rows = self.db.rows(
            """SELECT * FROM postings WHERE ledger=? AND settlement IS NULL
                              AND occurred<=? ORDER BY id""",
            (ledger, cutoff),
        )
        require(bool(rows), "该截止日期前没有尚未结算的已审核流水")
        net = {}
        for row in rows:
            for uid, amount in json.loads(row["balances"]).items():
                uid = int(uid)
                net[uid] = net.get(uid, 0) + amount
        plan = transfer_plan(net)
        result = self.db.insert(
            "settlements",
            {"ledger": ledger, "initiator": self.user, "cutoff": cutoff, "created": now()},
        )
        for payer, payee, amount in plan:
            self.db.insert(
                "transfers",
                {"settlement": result, "payer": payer, "payee": payee, "amount": amount},
            )
        for row in rows:
            self.db.execute("UPDATE postings SET settlement=? WHERE id=?", (result, row["id"]))
        self.log(ledger, "settle", f"截止 {cutoff}，{len(plan)} 条转账建议")
        return result

    def settlements(self, ledger):
        member = self.access(ledger, active=False)
        result = self.db.rows(
            "SELECT * FROM settlements WHERE ledger=? ORDER BY id DESC", (ledger,)
        )
        for settlement in result:
            transfers = self.db.rows(
                "SELECT * FROM transfers WHERE settlement=? ORDER BY id", (settlement["id"],)
            )
            complete = all(row["payer_confirmed"] and row["payee_confirmed"] for row in transfers)
            partly = any(row["payer_confirmed"] or row["payee_confirmed"] for row in transfers)
            settlement["state"] = "已完成" if complete else "部分确认" if partly else "待确认"
            settlement["complete"] = complete
            settlement["transfers"] = [
                row
                for row in transfers
                if member["active"] or self.user in {row["payer"], row["payee"]}
            ]
        return result

    @command
    def confirm(self, transfer):
        row = self.db.one(
            """SELECT t.*,s.ledger FROM transfers t JOIN settlements s
                            ON t.settlement=s.id WHERE t.id=?""",
            (transfer,),
        )
        require(row is not None, "转账条目不存在")
        self.access(row["ledger"], active=False)
        require(self.user in {row["payer"], row["payee"]}, "只有转账付款方或收款方可以确认")
        column = "payer_confirmed" if self.user == row["payer"] else "payee_confirmed"
        require(not row[column], "你已经确认过这笔转账")
        self.db.execute(f"UPDATE transfers SET {column}=1 WHERE id=?", (transfer,))
        self.log(
            row["ledger"],
            "confirm",
            f"结算 #{row['settlement']} 转账 #{transfer}",
            clear_votes=False,
        )

    def logs(self, ledger):
        member = self.access(ledger, active=False)
        sql = """SELECT l.*,u.name AS actor_name,r.title AS record_title
                 FROM logs l JOIN users u ON l.actor=u.id
                 LEFT JOIN records r ON l.record=r.id WHERE l.ledger=?"""
        values = [ledger]
        if member["role"] == "member" or not member["active"]:
            sql += " AND (l.actor=? OR r.creator=?)"
            values.extend([self.user, self.user])
        return self.db.rows(sql + " ORDER BY l.id DESC", values)

    def outstanding(self, ledger, user=None):
        pending = self.db.rows(
            "SELECT id FROM records WHERE ledger=? AND status='pending'", (ledger,)
        )
        if user is not None:
            pending = [row for row in pending if self.related(self.raw_record(row["id"]), user)]
        if pending:
            return True
        for row in self.postings(ledger, unsettled=True):
            net = json.loads(row["balances"])
            relevant = any(net.values()) if user is None else bool(net.get(str(user), 0))
            if relevant:
                return True
        for settlement in self.settlements(ledger):
            for row in settlement["transfers"]:
                if (user is None or user in {row["payer"], row["payee"]}) and not (
                    row["payer_confirmed"] and row["payee_confirmed"]
                ):
                    return True
        return False

    @staticmethod
    def related(record, user):
        return user in {record["creator"], record["actor"]} or any(
            row["user"] == user for row in record["allocations"]
        )

    @command
    def leave(self, ledger):
        self.open_book(ledger)
        require(self.access(ledger)["role"] != "owner", "所有者须先转让所有权才能退出")
        require(not self.outstanding(ledger, self.user), "存在与你有关的待审核记录或未结清费用")
        self.db.execute(
            "UPDATE members SET active=0 WHERE ledger=? AND user=?", (ledger, self.user)
        )
        self.ensure_two_person_admin(ledger)
        self.log(ledger, "leave")

    @command
    def vote_close(self, ledger):
        self.open_book(ledger)
        self.db.execute(
            "INSERT OR IGNORE INTO close_votes(ledger,user) VALUES(?,?)", (ledger, self.user)
        )
        self.log(ledger, "vote-close", "同意保留未结费用并关闭账本", clear_votes=False)

    @command
    def close_book(self, ledger):
        self.open_book(ledger)
        self.owner(ledger)
        require(
            not self.db.one(
                "SELECT id FROM records WHERE ledger=? AND status='pending'", (ledger,)
            ),
            "请先处理全部待审核记录",
        )
        if self.outstanding(ledger):
            missing = self.db.rows(
                """SELECT user FROM members WHERE ledger=? AND active=1
                                     AND user NOT IN (SELECT user FROM close_votes WHERE ledger=?)""",
                (ledger, ledger),
            )
            require(not missing, "仍有未结费用，需要全部在册成员同意关闭")
        self.db.execute("UPDATE ledgers SET closed=1 WHERE id=?", (ledger,))
        self.db.execute(
            "UPDATE invitations SET status='revoked' WHERE ledger=? AND status='pending'", (ledger,)
        )
        self.log(ledger, "close", "关闭并保留历史记录")
