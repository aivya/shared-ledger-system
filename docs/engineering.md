# Python 桌面版本工程说明

## UML 到实现的映射

本实现依据本人的实验一需求和实验二图，参考副本位于 design/UI界面、design/UML。

| UML 对象 / 职责 | Python / SQLite 对应 |
|---|---|
| User | Service.register/login，users 表，本机身份模拟 |
| Ledger、LedgerMember | 账本及成员服务，ledgers / members 表 |
| Invitation | invitations 表和 invite/respond，接受 / 拒绝 / 撤销不可重复使用 |
| Transaction、Allocation | Draft/Allocation 值对象，records / allocations 表 |
| ReviewRecord | review，reviews 表，禁止审核本人提交项 |
| Budget | set_budget/budgets，budgets 表，按月份和类别使用率 |
| Settlement、Transfer | settle/confirm，settlements / transfers 表，双方分别确认 |
| OperationLog | logs 表，成功变更与业务事务共同保存 |
| 设计外补充 Posting | postings 表，仅追加调整流水，冻结结算归属 |
| 表现层 | app.py 窗口与导航、pages.py 八个页面、editor.py 原生表单 |
| 通用界面组件 | widgets.py 原生控件及 Canvas 圆角卡片，dialogs.py 对话框 |
| 数据访问层 | database.py，外键、检查约束、事务、完整性检查和备份 |

## 核心约束

所有变更使用 BEGIN IMMEDIATE 写事务；失败回滚业务、流水、审核和日志。参数化 SQL 防止把输入拼入查询，只有内部固定表名 / 列名用于 SQL 结构。SQLite WAL 支持读取与串行写入，版本号拒绝过期修改。请求标识在同账本、同提交人范围唯一，同请求重试返回已有记录而不覆盖内容。

收支状态为 pending / approved / rejected / withdrawn / voided，按本人 UML 实现。新记录与更正需他人审核，已审核记录不能原位修改；驳回可修改重提，撤回不可再次审核。统计仅取 approved 且未被有效更正替代的记录。

金额用整数分，正数且单笔最多十亿元。支出平均向上取整，尾差归实际付款人；收入尾分按 ID 分配。自定义金额合计须一致。日期精确到日且不得晚于当天。

更正新建关联记录，审核通过后反向冲减原记录再记新流水，并设置替代关系。未结算历史按原日期调整；已冻结部分的调整按操作当日进入下次结算。旧结算金额和确认状态不被后续更正覆盖。零净额结算无转账项，直接完成。没有新流水时拒绝生成重复空结算。

退出前处理相关待审核项、未结算费用和未完成转账；所有者先转让。退出后保留历史查询及相关转账确认；更正中可保留原记录涉及的已退出成员。关闭前必须处理所有待审核记录，带未结费用关闭需要全体在册成员同意；业务变更清空同意票。关闭后仍可确认既有转账。

## 界面与运行边界

八个主页面保留白底、浅蓝卡片及底部五项导航，补充注册、账本选择、邀请收件箱和设置。控件为 Tkinter 原生控件，无 GUI 工具自动生成代码。原图的日期、人名和金额替换为实际账本内容，不是静态截图。

默认使用 CNY 显示人民币符号；账本允许记录三字母货币代码，但不做汇率转换。用户身份无密码，仅用于单机课堂演示。SQLite 数据不是旧 C++ 自定义快照格式；旧数据已保留在备份，不自动覆盖或转换。

数据库备份通过 SQLite backup API 生成一致快照，拒绝覆盖现有备份。不要只复制运行中的主数据库文件，WAL 尚未合并的数据可能在伴随文件中。数据文件不存在时创建；格式错误或不支持的版本会明确报错，不清空文件。

## 构建和源代码规模

纯 Python 标准库运行依赖。构建使用 compileall 检查与 zipapp 打包；`.pyz` 依然需要 Python + Tcl/Tk。完整检查命令见 README 和 tests 文档。代码行数统计使用 tokenize/AST 排除空行、注释及文档字符串，仅统计 run.py 和 shared_ledger 的手写应用代码，不包含测试、工具、第三方库、设计参照或打包文件。

实验一 Git 提交保留原状，重写内容为其后的未提交工作。旧实现、旧数据和旧验证证据已归档；当前源码仅 Python。实验二不强制更新，保留原图并通过本说明描述实现差异。

界面清晰度更新：display.py 在 Tk 窗口创建前配置 Windows 系统 DPI 感知，widgets.py 使用同一缩放比例设置卡片、按钮、头像和页面宽度。圆角操作按钮保留原生按钮的键盘焦点与激活能力；新增导航使用圆形表面。实际 200% DPI 的布局验证见 lab3/evidence/python-desktop/dpi-layout.json，本次未使用屏幕捕获；旧 home/records/editor 截图为改进前的历史界面。
