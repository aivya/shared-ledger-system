# 家庭共享账本 · Python 原生桌面版

按本人实验一需求和实验二的八张 UI 图重写。Python + Tkinter + SQLite，所有应用依赖均来自 Python 标准库；不使用浏览器、HTTP 服务、C++、CMake 或 Node.js。

## 直接运行

安装 Python 3.10+，需包含 Tcl/Tk（Windows 官方安装包通常默认包含）。本机已验证 Python 3.12、Tk 8.6、SQLite 3.45.3。

```powershell
python run.py
```

也可以双击 `run_ledger.cmd`。已关联 `.pyw` 时双击 `run_ledger.pyw` 只打开桌面窗口；没有关联时使用上述命令。关闭应用窗口即关闭数据库并退出程序，没有后台服务器。

Windows 高分屏在创建窗口前启用系统 DPI 感知，保持文字清晰；默认启动窗口按屏幕高度减去约 140 像素计算，宽度按展示比例同步调整并居中，为标题栏和任务栏留出空间。首页与普通记账表单在本机默认窗口中可完整显示；长列表继续滚动，手动调整窗口不改变显示密度。修改版本后须完全关闭旧窗口再启动，新 DPI 设置才会生效。

想先体验四位成员和完整账目，双击 `run_demo.cmd`，或：

```powershell
python run.py --demo
```

正式数据默认 `data/ledger.sqlite3`，演示数据是独立的 `data/demo.sqlite3`。演示数据第一次创建，之后保留操作结果，不反复重置。`--data 路径.sqlite3` 可指定独立数据库。演示与正式数据不混用。

## 使用

- 顶部选择本机身份，或“注册”创建用户。这是无密码的本机身份模拟，不是联网认证系统。
- 新建账本后，所有者自动加入；其他用户先注册，再由所有者或管理员从“成员管理”邀请。受邀人切换身份，在“账本 / 邀请”接受。
- 所有者可在成员管理设置管理员、转让所有权。审核自己提交的记录被业务层禁止，所以需要另一位管理员互相审核。
- 底部“＋”填写名称、金额、类别、日期、实际收付款人、参与成员及平均 / 自定义分摊。
- 明细按日期分组，可按类型、状态、类别、成员、日期、金额和关键词组合筛选。点击记录名称查看详情及按权限修改、撤回、更正或作废。
- “审核”处理待审核项；批准后才进入统计。驳回必须填写原因，修改后重新待审。已审核记录不能直接修改。
- 首页进入成员、统计与预算、操作日志。预算类别 `*` 表示总预算；达到 80% 警告，超预算不拦截记账。
- “结算”按截止日期冻结尚未结算的流水，列出转账建议。付款人与收款人分别切换身份，在真实线下转账后确认；软件不会实际划款。
- 账本设置支持编辑、受约束退出、关闭及数据库备份。关闭保留历史，不进行物理删除。F5 刷新当前界面。

支出平均分摊向上取整（100 元三人各 33.34），额外尾差归实际付款人，原始支出不变；收入尾分按用户 ID 升序分配，合计严格一致。自定义金额必须等于总金额。金额按整数分处理。

## 构建与验证

不需要 pip 安装运行依赖。构建使用标准库 `compileall` 和 `zipapp`：

```powershell
python -m tools.build
python dist/shared_ledger.pyz --demo
python -m unittest discover -s tests -v
python tools/source_metrics.py
```

也可运行 `powershell -ExecutionPolicy Bypass -File build.ps1` 一次构建、测试、统计。`.pyz` 是 Python 应用包，仍需要带 Tk 的 Python，不是独立 EXE。源码版本数据库在项目 data；从 dist 启动的包默认在 dist/data 保存数据库。需要共用时用 `--data` 明确指定同一文件。

测试含业务规则、事务回滚、SQLite 备份、请求幂等、过期版本、随机结算守恒和实际 Tk 组件渲染 / 表单提交。桌面测试需要可创建 Tk 窗口的桌面会话。测试仅使用 build 中临时数据库，不接触正式账本。

可选开发检查：`ruff check shared_ledger tests tools run.py` 和 `ruff format --check shared_ledger tests tools run.py`。Ruff 不参与运行和构建。已有检查工具在 lab3/tools/python-lint。

## 项目材料

`shared_ledger` 为应用源码；`tests` 为本版本测试；`tools` 为本版本构建和统计；`docs/design` 是从本人 lab2 复制的 UI、UML 设计参照。工程映射见 [工程说明](docs/engineering.md)，测试范围见 [测试说明](docs/testing.md)。`requirements.md` 与 `chat.txt` 保持实验一原文。

Git 基线仍是 `402a260` / `lab1-final`，没有改写历史。之前未提交的 C++ / 浏览器实现及其数据已归档到 `lab3/history/before-python-rewrite-20261124`；它们不属于当前 Python 项目，不会混入新提交。旧数据是不同格式，未自动导入新的 SQLite 数据库。实验报告须本人独立撰写。
