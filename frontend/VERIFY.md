# 前端验证记录（2026-11-30 实测）

环境：Node v24.22.1 / npm 10.9.4，后端 FastAPI 以默认 SQLite 在 :8000 启动（种子数据）。

## 1. 依赖安装 ✅
`npm install` 成功（Vue 3.5 / Vite 5.4 / Element Plus 2.8 / Pinia 2.2 / Axios 1.7 / ECharts 5.5）。

## 2. 生产构建 ✅
`npm run build` 成功，约 29s，产出 dist/（各页面路由级分包：Login/Customers/CustomerDetail/Opportunities/Products/Orders/Admin/AiWorkbench/Dashboard 等）。
仅有 Rollup 的 chunk >500kB 警告（Element Plus + ECharts 全量引入所致），不影响运行；后续可用按需引入/手动分包优化。

## 3. 前后端联调（dev server + vite 代理）✅
启动后端（:8000）与前端 dev server（:5173）后 curl 实测：
- `GET http://localhost:5173/` → 200，返回 index.html（含标题「客户赋能平台 · CRM + AI 智能体」与 /src/main.js 入口）。
- 经代理 `POST /api/auth/login`（sales/sales123）→ 200，拿到 access_token，证明 vite `/api` → `localhost:8000` 代理生效。
- 经代理 `GET /api/stats/personal`（带 JWT）→ customer_count=5、order_count=7、sales_amount=56200.0、conversion_rate=0.1667，与后端 VERIFY.md 数据一致。
- 经代理 `POST /api/ai/profile`（customer_id=1）→ 返回结构化画像（tags、value_level=中、total_spend=26600.0、source=rule-mock）；该调用按后端设计写入 1 条 ai_record 留痕。
- 直连后端 `POST /api/auth/login`（admin/admin123）→ 200，user.role_code=admin。

## 4. 收尾
验证后已停止前端 dev server 与后端进程。日常启动按 frontend/README.md：先起后端，再 `npm run dev`。

## 未做 / 已知事项
- 未做浏览器内的逐页点击验收（无浏览器环境），页面交互以构建通过 + 接口联调为准。
- 订单列表的「已回款」列会对每笔订单各调一次 payments 接口汇总（演示数据量小可接受，数据量大时应由后端加汇总字段）。
- AI 周报页的指定成员下拉依赖 /api/users（仅 admin），非 admin 登录时自动降级为「生成本人周报」。

## 终版验证（2026-11-30，代码完善后）

- `npm run build` ✅ 通过（约 17s；仍有 chunk >500kB 的常规提示，不影响运行）。
- 本轮改动：Orders 页已回款列改用后端聚合字段 paid_amount（去掉逐单查回款的 N+1）；
  Customers 页新增导出 Excel（下载后端 xlsx）与导入 Excel（展示成功/跳过计数与错误行）按钮；
  Dashboard 新增「待办提醒」卡片（数据来自 GET /api/reminders，含过期标红）；
  AiWorkbench 顶部说明改为按 source 字段区分 llm / rule-mock。
- 联调 ✅：起后端 :8000 + 前端 dev :5173，首页 200；经 vite 代理登录 sales 成功；
  经代理 GET /api/reminders → total=5；GET /api/stats/personal 与后端一致（56200.0 / 0.1667）。
- 仍未做浏览器内逐页点击验收（无浏览器环境），以构建 + 接口联调为准。
