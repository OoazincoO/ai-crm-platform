# 客户赋能平台（CRM + AI 智能体）

《基于Python的AI实践》小组项目 1 —— 面向企业客户经营场景的全栈应用：客户信息与员工业绩统一管理，客户消费记录跟踪，客户统计与潜力识别，并向客户精准推荐服务与商品。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | FastAPI + SQLAlchemy + Pydantic + PyMySQL |
| 前端 | Vue 3 + Vite |
| 数据库 | MySQL 8（开发环境可退回 SQLite 零配置启动） |
| 部署 | Docker Compose（前端 + 后端 + MySQL 一键起） |
| AI | 大模型 API 调用（客服画像、话术生成、潜力识别、周报、智能推荐） |

## 目录结构

```
├── backend/            后端服务（FastAPI）
│   ├── app/            应用代码（routers / models / ai_service）
│   └── tests/          接口测试
├── frontend/           前端工程（Vue 3 + Vite）
├── docs-draft/         文档草稿
├── 运行截图/            功能演示截图
├── docker-compose.yml  一键启动编排
├── 迭代一-需求与架构提纲.md
├── 迭代二交付说明.md
└── 终版交付说明.md
```

## 快速启动

### 方式一：Docker Compose（推荐课堂演示）

```bash
docker compose up --build
```

- 前端：http://localhost:8080
- 接口文档：http://localhost:8000/docs

### 方式二：本地直接运行后端

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

首次启动自动建表并写入种子数据，接口文档见 http://127.0.0.1:8000/docs

### 切换 MySQL

设置环境变量 `DATABASE_URL` 即可（不设置则默认 SQLite）：

```
mysql+pymysql://root:123456@localhost:3306/crm_ai?charset=utf8mb4
```

## 演示账号

| 账号 | 密码 | 角色 | 数据范围 |
|---|---|---|---|
| admin | admin123 | 超级管理员 | 全部数据 + 用户/部门/角色管理 |
| manager | manager123 | 部门经理 | 本部门数据 |
| sales | sales123 | 销售专员 | 仅本人名下数据 |

## 文档

- [迭代一：需求与架构提纲](迭代一-需求与架构提纲.md)
- [迭代二交付说明](迭代二交付说明.md)
- [终版交付说明](终版交付说明.md)
- [改动说明](改动说明.md)
- [后端自检记录](backend/VERIFY.md)
