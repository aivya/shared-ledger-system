# Python 原生桌面测试

运行 `python -m unittest discover -s tests -v`，测试使用 build 下独立临时目录，不操作正常 data。Python / Tcl/Tk 和桌面会话是执行桌面测试的条件；不需要浏览器、服务器或第三方测试框架。

| 模块 | 覆盖 |
|---|---|
| test_business.MoneyTests | 金额边界、非法输入、日期、支出向上取整、收入尾分、自定义合计、重复成员、300 组固定种子随机结算守恒 |
| test_business.ServiceTests | 注册、账本、邀请、角色、跨账本权限、自审拒绝、幂等提交、过期版本、五状态、失败回滚、更正竞争、作废、结算截止与冻结、双向确认、收支抵消、组合查询、预算、退出与重邀、转让、关闭投票、日志范围、SQLite 备份及版本 |
| test_build.BuildTests | 标准库构建、包内不包含测试 / 数据 / 缓存、打包入口 --help |
| test_desktop.DesktopTests | 十个页面（含辅助页）的 Tk 组件创建、表单提交后显示状态、他人审核、自定义分摊错误保留表单、普通成员页面、模态表单提交 |

只运行业务：`python -m unittest discover -s tests -p test_business.py -v`。
只运行桌面：`python -m unittest discover -s tests -p test_desktop.py -v`。

构建：`python -m tools.build`，检查打包入口：`python dist/shared_ledger.pyz --help`。源码规模：`python tools/source_metrics.py`。

样式：可选 Ruff 的 check 与 format --check，配置在 pyproject.toml。它只用于开发，不属于应用依赖。本机版本和真实验证结果保存到 lab3/evidence/python-desktop。

实际原生窗口验收检查首页、底部明细导航、新增收支入口与关闭窗口退出；截图位于同一证据目录。自动桌面测试使用真实 Tk 组件调用，不冒充逐像素测试或全部鼠标键盘自动化。未生成新版本的代码覆盖率，旧 C++ 覆盖率不代表本版本。
