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
