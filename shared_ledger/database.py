"""SQLite repository. Each command commits its data and audit log atomically."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .domain import LedgerError

SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL
);
CREATE TABLE ledgers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, currency TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '', closed INTEGER NOT NULL DEFAULT 0
    CHECK(closed IN (0,1))
);
CREATE TABLE members (
    ledger INTEGER NOT NULL REFERENCES ledgers(id),
    user INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK(role IN ('owner','admin','member')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    joined TEXT NOT NULL, PRIMARY KEY(ledger,user)
);
CREATE UNIQUE INDEX one_owner ON members(ledger) WHERE role='owner' AND active=1;
CREATE TABLE invitations (
    id INTEGER PRIMARY KEY, ledger INTEGER NOT NULL REFERENCES ledgers(id),
    sender INTEGER NOT NULL REFERENCES users(id),
    recipient INTEGER NOT NULL REFERENCES users(id),
    status TEXT NOT NULL CHECK(status IN ('pending','accepted','rejected','revoked')),
    created TEXT NOT NULL
);
CREATE UNIQUE INDEX pending_invitation ON invitations(ledger,recipient)
    WHERE status='pending';
CREATE TABLE records (
    id INTEGER PRIMARY KEY, ledger INTEGER NOT NULL REFERENCES ledgers(id),
    creator INTEGER NOT NULL REFERENCES users(id), actor INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK(kind IN ('expense','income')),
    amount INTEGER NOT NULL CHECK(amount>0 AND amount<=100000000000),
    title TEXT NOT NULL, category TEXT NOT NULL, occurred TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','withdrawn','voided')),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version>0),
    corrects INTEGER REFERENCES records(id), replaced_by INTEGER REFERENCES records(id),
    request_key TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    UNIQUE(ledger,creator,request_key)
);
CREATE TABLE allocations (
    record INTEGER NOT NULL REFERENCES records(id),
    user INTEGER NOT NULL REFERENCES users(id), amount INTEGER NOT NULL CHECK(amount>=0),
    PRIMARY KEY(record,user)
);
CREATE TABLE reviews (
    id INTEGER PRIMARY KEY, record INTEGER NOT NULL REFERENCES records(id),
    reviewer INTEGER NOT NULL REFERENCES users(id), approved INTEGER NOT NULL CHECK(approved IN (0,1)),
    reason TEXT NOT NULL, reviewed TEXT NOT NULL
);
CREATE TABLE budgets (
    ledger INTEGER NOT NULL REFERENCES ledgers(id), month TEXT NOT NULL,
    category TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0 AND amount<=100000000000),
    PRIMARY KEY(ledger,month,category)
);
CREATE TABLE settlements (
    id INTEGER PRIMARY KEY, ledger INTEGER NOT NULL REFERENCES ledgers(id),
    initiator INTEGER NOT NULL REFERENCES users(id), cutoff TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE postings (
    id INTEGER PRIMARY KEY, ledger INTEGER NOT NULL REFERENCES ledgers(id),
    record INTEGER NOT NULL REFERENCES records(id), occurred TEXT NOT NULL,
    settlement INTEGER REFERENCES settlements(id), balances TEXT NOT NULL
);
CREATE TABLE transfers (
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    payer INTEGER NOT NULL REFERENCES users(id), payee INTEGER NOT NULL REFERENCES users(id),
    amount INTEGER NOT NULL CHECK(amount>0),
    payer_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(payer_confirmed IN (0,1)),
    payee_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(payee_confirmed IN (0,1)),
    CHECK(payer<>payee)
);
CREATE TABLE logs (
    id INTEGER PRIMARY KEY, ledger INTEGER NOT NULL REFERENCES ledgers(id),
    actor INTEGER NOT NULL REFERENCES users(id), record INTEGER REFERENCES records(id),
    action TEXT NOT NULL, details TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE close_votes (
    ledger INTEGER NOT NULL REFERENCES ledgers(id), user INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY(ledger,user)
);
PRAGMA user_version=1;
"""


class Database:
    def __init__(self, filename):
        self.path = Path(filename).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        version = self.connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            try:
                self.connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
            except sqlite3.Error:
                self.connection.close()
                raise
        elif version != 1:
            self.connection.close()
            raise LedgerError("数据库版本不受支持，请保留文件并使用匹配版本的软件")
        self.connection.execute("PRAGMA journal_mode=WAL")
        result = self.connection.execute("PRAGMA quick_check").fetchone()[0]
        if result != "ok":
            self.connection.close()
            raise LedgerError("数据库完整性检查失败，请从备份恢复")

    def close(self):
        self.connection.close()

    @contextmanager
    def atomic(self):
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            yield
            self.connection.execute("COMMIT")
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def execute(self, sql, parameters=()):
        return self.connection.execute(sql, parameters)

    def rows(self, sql, parameters=()):
        return [dict(row) for row in self.execute(sql, parameters).fetchall()]

    def one(self, sql, parameters=()):
        row = self.execute(sql, parameters).fetchone()
        return dict(row) if row is not None else None

    def insert(self, table, values):
        # Table and column names are internal constants, values are always bound.
        columns = ",".join(values)
        marks = ",".join("?" for _ in values)
        return self.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values())
        ).lastrowid

    def backup(self, destination):
        target = Path(destination).resolve()
        if target == self.path:
            raise LedgerError("备份路径不能与当前数据库相同")
        if target.exists():
            raise LedgerError("备份文件已经存在，请使用新的文件名")
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target)) as connection:
            self.connection.backup(connection)
