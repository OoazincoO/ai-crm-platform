# AI 客户赋能平台（CRM）

面向企业客户经营场景的全栈 CRM 系统：客户、商机、订单、产品统一管理，员工业绩与客户消费记录跟踪，并接入大模型提供客户画像、跟进话术、潜力评估、周报生成与产品推荐五项 AI 能力。

## 功能一览

- **客户经营**：客户档案与跟进记录、商机六阶段管道（初次接触 → 需求确认 → 方案报价 → 合同签订 → 成交 / 流失）、订单与回款、产品目录
- **权限与数据隔离**：管理员 / 部门经理 / 销售专员三级角色，数据范围按角色严格隔离（全部 / 本部门 / 仅本人），越权访问统一返回 404
- **AI 工作台**（DeepSeek）：客户画像、跟进话术生成、购买潜力评估、销售周报、产品推荐；每次调用自动落审计记录，结果标注来源（大模型 / 规则降级）
- **系统管理**：用户、部门、角色管理；JWT 登录鉴权（令牌版本控制 + 刷新续期）
- **数据看板**：客户统计、商机漏斗、业绩概览

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | FastAPI + SQLAlchemy + Pydantic（57 个 API 接口） |
| 前端 | Vue 3 + Vite（9 个页面） |
| 数据库 | MySQL 8（Docker 部署）；本地开发可零配置退回 SQLite |
| AI | DeepSeek API（无 Key 时自动降级为规则引擎并如实标注） |
| 部署 | Docker Compose（前端 + 后端 + MySQL 一键启动，已实机验证） |
| 测试 | pytest 36 个用例，全部通过 |

## 快速启动

### 方式一：Docker Compose（推荐）

```bash
docker compose up --build
```

- 前端：http://localhost:8080
- 接口文档：http://localhost:8000/docs

> 若解压目录名为纯中文，Compose 项目名可能为空，改用 `docker compose -p crm up --build`。

### 方式二：本地运行

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows；Linux/macOS 用 source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

首次启动自动建表并写入种子数据。前端：`cd frontend && npm install && npm run dev`。

切换 MySQL：设置环境变量 `DATABASE_URL`（不设置则默认 SQLite）：

```
mysql+pymysql://root:123456@localhost:3306/crm_ai?charset=utf8mb4
```

接入大模型：设置环境变量 `LLM_API_KEY`（DeepSeek），不设置则 AI 功能以规则引擎降级运行。

## 演示账号

种子数据内置三个演示账号（初始密码见 `backend/app/seed.py`）：

| 账号 | 角色 | 数据范围 |
|---|---|---|
| admin | 管理员 | 全部数据 + 用户 / 部门管理 |
| manager | 部门经理 | 本部门数据 |
| sales | 销售专员 | 仅本人名下数据 |

## 目录结构

```
├── backend/            后端服务（FastAPI）
│   ├── app/            应用代码（routers / models / ai_service）
│   └── tests/          接口测试
├── frontend/           前端工程（Vue 3 + Vite）
├── docs-draft/         设计文档草稿
├── docker-compose.yml  一键启动编排
└── 迭代一-需求与架构提纲.md / 迭代二交付说明.md / 终版交付说明.md
```
