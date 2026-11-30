# 项目1 后端 — 客户赋能平台（CRM + AI 智能体）

《基于Python的AI实践》小组项目1后端骨架：FastAPI + SQLAlchemy + Pydantic。
开发默认 SQLite 零配置启动；设置环境变量 `DATABASE_URL` 可切换 MySQL8。

## 启动

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

- 接口文档（Swagger）：http://127.0.0.1:8000/docs
- 首次启动自动建表并写入种子数据（用户表为空时）。
- 切换 MySQL：`DATABASE_URL=mysql+pymysql://user:pass@localhost:3306/crm_ai?charset=utf8mb4 .venv/bin/uvicorn app.main:app --port 8000`

## 演示账号（种子数据）

| 账号 | 密码 | 角色 | 数据范围 |
|---|---|---|---|
| admin | admin123 | 超级管理员 | 全部数据 + 用户/部门/角色管理 |
| manager | manager123 | 部门经理（销售一部） | 本部门数据 |
| sales | sales123 | 销售专员 | 只看自己名下数据 |

种子样例：1 个部门、4 个商品、6 个客户、7 个商机（覆盖各阶段）、7 笔订单（含回款记录），看板接口开箱有数据。

## 权限模型

JWT 登录（`POST /api/auth/login` 取 token，后续请求带 `Authorization: Bearer <token>`）。
数据可见范围在查询层统一过滤：sales → `owner_id=本人`，manager → `dept_id=本部门`，admin → 不过滤。

## 接口概览（终版共 51 个 API 操作，不含 / 与 /health）

- 认证 3：登录、当前用户、改密码
- 管理 11（仅 admin）：角色列表、用户 CRUD×5、部门 CRUD×5
- 客户 9：列表（分页/搜索/标签筛选）、新建、详情、修改、删除、跟进记录 查/增、Excel 导出/导入（加分项）
- 商机 6：列表（可按阶段筛）、新建、详情、修改、阶段更新（自动带默认成交概率）、删除
- 商品 5：CRUD（写操作限 admin/manager）
- 订单 6：列表（含后端聚合 paid_amount 已回款）、新建（按商品价自动算金额）、详情、状态流转（状态机校验合法流转，非法返回 400）、回款 查/增
- 提醒 1（加分项）：`/api/reminders` 到期提醒（跟进到期/商机预计成交/待付款订单，按数据范围过滤）
- 看板 5：`/api/stats/personal` 个人业绩、`/department` 部门业绩、`/conversion` 转化率、`/opportunity-stage` 商机阶段分布、`/monthly-trend` 月度趋势（近6个月）
- AI 5（规则模拟占位，结果写入 ai_record 表）：`/api/ai/profile` 客户画像、`/script` 话术生成、`/potential` 潜力识别、`/weekly-report` 周报生成、`/recommend` 智能推荐

## AI 接入点

`app/llm_client.py` 已实现 OpenAI 兼容协议调用：设置环境变量 `LLM_API_KEY`（及可选 `LLM_BASE_URL`、`LLM_MODEL`，见 `.env.example`）后，AI 五功能优先用真实大模型生成并要求返回 JSON；无 Key、超时或解析失败时自动降级为 `app/ai_service.py` 的规则模拟结果。响应 `source` 字段标注来源（`llm` / `rule-mock`）。不要把真实 Key 写进代码或仓库。本项目开发环境未配置 Key，真实大模型未实际调用验证。

## 测试

```bash
.venv/bin/pip install -r requirements.txt   # 含 pytest / httpx / openpyxl
.venv/bin/python -m pytest tests/ -q        # 20 个用例，独立临时库
```

## Docker（加分项）

项目根目录 `docker-compose.yml` 编排 MySQL8 + 后端 + 前端（nginx 托管并反代 /api），一条命令 `docker compose up --build` 启动，前端访问 http://localhost:8080 。当前开发环境无 Docker，仅做 YAML 语法校验，未实机验证。

## 目录

```
app/
  main.py        入口：建表、种子、挂载路由
  config.py      DATABASE_URL / JWT 配置（环境变量）
  database.py    引擎与会话
  models.py      10 张表 ORM 模型
  schemas.py     Pydantic 入/出参
  security.py    密码哈希、JWT、角色校验、数据范围过滤
  seed.py        种子数据
  llm_client.py  大模型调用封装入口（TODO 接入点）
  ai_service.py  AI 五功能的规则模拟实现
  routers/       auth / admin / customers / opportunities / products / orders / stats / ai
```

验证记录见 VERIFY.md。
