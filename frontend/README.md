# 项目1 前端 — 客户赋能平台（CRM + AI 智能体）

Vue 3 + Vite + Element Plus + Pinia + Axios + ECharts，对接后端 FastAPI（接口见 `../backend/README.md`）。

## 启动（先起后端，再起前端）

后端（另开一个终端，默认 http://localhost:8000）：

```bash
cd ../backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd ../frontend
npm install
npm run dev        # 开发服务器 http://localhost:5173
```

开发环境下 vite 已配置代理：`/api` → `http://localhost:8000`（见 `vite.config.js`）。
生产构建 `npm run build` 产出 `dist/`，前端请求仍用相对路径 `/api`，部署时由 Nginx 或后端静态托管转发到后端服务。

## 演示账号（后端种子数据）

| 账号 | 密码 | 角色 | 可见范围 |
|---|---|---|---|
| admin | admin123 | 超级管理员 | 全部数据 + 用户/部门/角色管理页 |
| manager | manager123 | 部门经理 | 本部门数据 |
| sales | sales123 | 销售专员 | 仅本人名下数据 |

## 页面清单

| 路由 | 页面 | 说明 |
|---|---|---|
| /login | 登录页 | JWT 登录，登录后 token 存 localStorage，Axios 自动携带 |
| /dashboard | 数据看板 | 指标卡（客户/订单/销售额/转化率）+ 转化漏斗、商机阶段饼图、月度趋势柱线图、部门业绩柱状图与成员表，数据来自 `/api/stats/*` 5 个接口 |
| /customers | 客户管理 | 关键词/标签搜索、分页、新建/编辑/删除 |
| /customers/:id | 客户详情 | 基本信息 + 跟进记录时间线，可添加跟进（含下次跟进时间），可跳转 AI 工作台分析该客户 |
| /opportunities | 商机管理 | 看板视图（按 6 个阶段分列，列内可直接推进阶段）/ 列表视图切换、新建/编辑/删除，阶段更新走 `PUT /stage`（概率由后端自动调整） |
| /products | 商品管理 | 商品 CRUD（写操作后端限 admin/manager） |
| /orders | 订单管理 | 按状态筛选、新建订单（金额后端按单价自动计算）、行内改状态、回款记录抽屉（查看/新增回款，列表显示已回款汇总） |
| /ai | AI 工作台 | 5 个标签页：客户画像（标签/价值等级/依据）、话术生成（话术+两版邮件模板）、潜力识别（评分仪表盘/高潜力标记/建议）、周报生成（完成/进展/问题/下周计划）、智能推荐（TopN 商品卡+推荐理由），调用 `/api/ai/*`。当前后端为规则模拟结果（source: rule-mock），接入真实大模型后页面不变 |
| /admin | 用户与部门 | 仅 admin 可见：用户 CRUD、部门 CRUD、角色只读列表 |

## 技术要点

- Axios 拦截器：请求自动加 `Authorization: Bearer <token>`；响应 401 自动清 token 并跳登录，其余错误弹出后端 `detail`。
- Pinia `auth` store 管理登录态与角色（`role_code`），路由守卫拦截未登录与非 admin 访问 /admin。
- ECharts 封装为 `src/components/Chart.vue`，option 变化自动重绘、自适应窗口尺寸。

验证记录见 VERIFY.md。

## 终版新增（2026-11-30）
- 客户页：导出 Excel / 导入 Excel（结果提示含错误行信息）
- 看板页：待办提醒卡片（跟进到期、商机预计成交、待付款订单，过期标红）
- 订单页：已回款金额改用后端聚合字段 paid_amount
- Docker：根目录 docker-compose 起全套时，本前端由 nginx 托管并反代 /api（见 frontend/Dockerfile 与 nginx.conf）
