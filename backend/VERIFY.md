# 验证记录（2026-11-29 实测）

环境：Python 3.12.3，venv 安装 requirements（FastAPI 0.165.0 / SQLAlchemy 2.1.9），
`uvicorn app.main:app --port 8011`，SQLite 默认库。以下均为 curl 实测结果摘要。

## 必测三步 ✅
1. 登录 `POST /api/auth/login`（sales/sales123）→ 200，返回 access_token 与用户信息（role_code=sales）。
2. 客户列表 `GET /api/customers`（sales token）→ total=5（只看自己名下，权限范围生效）。
3. 看板 `GET /api/stats/personal` → customer_count=5、order_count=7、sales_amount=56200.0、won_count=1、conversion_rate=0.1667。

## 扩展实测 ✅
- 看板其余 4 接口（department / conversion / opportunity-stage / monthly-trend）均 200 且有数据；月度趋势覆盖近 6 个月，商机阶段分布 6 个阶段齐全。
- 权限范围对比：manager 客户 total=6（本部门全部，含 sales 的 5 个 + 自己 1 个），sales=5；错误密码登录返回 401。
- 写操作链路：新建客户 → 加跟进记录 → 新建商机 → PUT /stage 改到「方案报价」（概率自动变 50）→ 新建订单（金额按商品价自动算 19800）→ POST 回款 19800 成功。
- AI 五接口（profile / script / potential / weekly-report / recommend）均返回结构化结果（带 source: "rule-mock"），且 ai_record 表落库 5 条，类型齐全。
- admin 登录后 GET /api/users 返回 3 个演示账号。

## 接口计数
OpenAPI 统计：32 条路径、50 个操作，其中 API 操作 48 个（另 2 个为 / 与 /health）。

## 收尾
验证产生的测试客户/订单已清除：删除 crm.db 后重新启动，种子重灌干净并复测（manager 客户 total=6、登录正常），服务已停止。日常启动直接按 README 命令即可，crm.db 会自动重建。

## 终版验证（2026-11-30，代码完善后）

环境同前（Python 3.12.3 / venv，新增依赖 httpx、openpyxl、pytest 已装入 .venv）。

### pytest 自动化测试 ✅
`tests/`（conftest.py + test_api.py）共 20 个用例，独立临时 SQLite 库运行，结果：**20 passed**。
覆盖：登录成功/错密 401/无 token 401、三角色数据范围（sales 5 / manager 6）、个人看板种子值（56200.0 / 0.1667）、
客户 CRUD+跟进链、客户越权 404、商机阶段流转（概率自动 50）、订单状态机合法与非法流转（含终态拦截、非法状态值）、
回款两笔聚合 paid_amount=5000、AI 五接口 rule-mock 结构、AI llm 链路（桩件替换 generate 返回 → source=llm）、
llm_client 无 Key 返回 None 与 JSON 提取、Excel 导出表头与行数、Excel 导入计数（created=1/skipped=1/错误行=3）与非 xlsx 拦截、
reminders 三类齐全且含过期项、删部门有引用被拦/空部门可删、删自己被拦/普通用户可删。

### curl 终版回归 ✅（删库重灌种子后实测）
- 登录 → 客户列表 total=5；reminders total=5（follow 2 / opportunity 2 / unpaid_order 1，含 1 条跟进已过期）
- 订单列表 paid_amount 与回款一致（ORD20260001 已完成 paid_amount=19800、ORD20260003 已付款 19600）
- GET /api/customers/export → 200，xlsx 5409 bytes，content-type 正确
- AI 画像 source=rule-mock（本环境未配置 LLM_API_KEY，真实大模型未实际调用，未验证项如实标注）
- 非法流转 PUT 待付款订单→已完成 → 400，detail 说明合法下一步

### Docker / MySQL（如实标注）
- 本环境无 docker 命令，docker-compose.yml 仅通过 PyYAML 语法解析校验，**未实机 build/up 验证**。
- MySQL 仅提供 DATABASE_URL 切换与 PyMySQL 依赖，**未实测**；全部测试基于 SQLite。

## 补充验证（2026-11-30，对照实验指导书的非功能项补齐）

### 日志记录 ✅（新增）
- `app/logging_config.py`：根日志器统一格式；控制台输出 + 可选 `LOG_FILE` 滚动文件（单文件 5MB、保留 3 份），级别由 `LOG_LEVEL` 控制。
- `main.py`：HTTP 中间件逐请求记录「方法 路径 -> 状态码 (耗时ms)」，4xx 记 WARNING、5xx 记 ERROR；全局异常处理器记录完整堆栈并对返回 500 与通用提示；启动时记录数据库驱动与库名（不打印含密码的连接串）。
- `security.py`：令牌校验失败、账号不存在/禁用、越权 403 写 WARNING（含 username/role/path，不记令牌原文）。
- `auth.py`：登录失败、账号禁用、改密失败写 WARNING；登录成功、改密成功写 INFO（只记用户名与来源 IP，绝不记密码）。
- 实测 `logs/app.log` 样例：
  `[INFO] crm.app: 应用启动完成：数据库=sqlite，库=./crm.db`
  `[INFO] crm.auth: 登录成功：username=admin role=admin ip=127.0.0.1`
  `[WARNING] crm.security: 越权访问被拒：username=sales role=sales path=/api/users`

### 基础数据校验 ✅（新增，返回 422）
| 场景 | 结果 |
|---|---|
| 新密码仅 3 位 | 422（下限 6 位） |
| 客户手机号填 abc | 422（允许空串或 5–20 位数字/符号） |
| 客户姓名为空 | 422 |
| 商机成交概率填 150 | 422（0–100） |
| 回款金额填 -1 | 422（必须 > 0） |
另有：用户名 3–50 位且限字母数字与 `_ . -`、下单数量 1–9999、商机/商品金额非负、跟进内容 1–1000 字、AI 场景与需求限长。

### 部门经理管理本部门员工 ✅（新增）
| 操作 | 经理（manager） | 管理员（admin） |
|---|---|---|
| 查看用户列表 | 200，仅本部门 | 200，全部 |
| 查看角色下拉 | 仅 sales | 全部角色 |
| 查看部门列表 | 403 | 200 |
| 新建用户 | 200，部门强制本部门、角色只能 sales | 200，不限 |
| 新建管理员账号 | 403 | 200 |
| 修改管理员资料 | 403 | 200 |
| 删除管理员 | 403 | 200 |
| 修改/删除本部门销售 | 200 | 200 |
销售专员访问 `/api/users` 仍为 403。

### 自动化测试 ✅
`tests/` 由 20 个用例增至 **22 个**，新增 `test_manager_manages_own_dept_staff`（经理权限四组边界）与 `test_input_validation`（四类脏数据 422）；执行结果 **22 passed**。

### 前端配套 ✅
- 路由 `/admin` 的 `adminOnly` 改为 `staffOnly`：管理员与经理可进，其余角色跳回看板。
- 左侧菜单对经理显示「用户与部门」。
- 管理页：经理只看到「本部门员工」页签，部门/角色页签与管理操作均隐藏；新建员工时部门锁定为本部门，角色下拉只有销售专员；非销售账号的操作列显示「不可操作」。
- `npm run build` 通过（构建产物 1.28MB 主包 + 按页分包）。
