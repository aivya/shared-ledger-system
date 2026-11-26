"""Deterministic demo content in a separate SQLite file, never real data."""

from .domain import Draft, today


def seed(service):
    if service.users():
        owner = service.users()[0]["id"]
        service.login(owner)
        books = service.books()
        return owner, books[0]["id"] if books else None
    ids = [service.register(name) for name in ["我", "林同学", "陈同学", "王同学"]]
    owner, admin, chen, wang = ids
    service.login(owner)
    ledger = service.create_book("家庭共享账本", "CNY", "桌面界面演示账本，数据与正式账本隔离")
    for uid in ids[1:]:
        invitation = service.invite(ledger, uid)
        service.login(uid)
        service.respond(invitation, "accept")
        service.login(owner)
    service.set_role(ledger, admin, "admin")
    rows = [
        ("expense", "120.00", "午餐", "餐饮", owner, "approved"),
        ("expense", "1580.00", "家庭聚餐", "餐饮", owner, "approved"),
        ("expense", "1500.00", "生活采购", "购物", chen, "approved"),
        ("expense", "80.00", "交通费", "交通", wang, "approved"),
        ("income", "6000.00", "共同收入", "收入", chen, "approved"),
        ("expense", "260.00", "超市购物", "购物", admin, "pending"),
        ("expense", "320.00", "周末聚餐", "餐饮", owner, "rejected"),
    ]
    for index, (kind, amount, title, category, creator, status) in enumerate(rows):
        service.login(creator)
        draft = Draft(kind, amount, title, category, today(), creator, tuple(ids[:3]))
        record = service.submit(ledger, draft, f"demo-{index}")
        if status != "pending":
            service.login(admin if creator != admin else owner)
            service.review(
                record, 1, status == "approved", "" if status == "approved" else "请核对金额"
            )
    service.login(owner)
    for category, amount in [("*", "5000"), ("餐饮", "1500"), ("购物", "2000"), ("交通", "1000")]:
        service.set_budget(ledger, today()[:7], category, amount)
    service.settle(ledger, today())
    return owner, ledger
