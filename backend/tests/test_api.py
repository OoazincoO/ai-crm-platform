"""项目1后端终版回归测试：pytest 全套。

运行：cd backend && .venv/bin/python -m pytest tests/ -q
使用独立临时 SQLite 库 + 种子数据；LLM_API_KEY 已在 conftest 中移除，AI 走 rule-mock。

覆盖范围（共 20 个用例，按文件内分节）：
- 登录与权限范围：登录态校验、错密码 401、无令牌 401、三角色数据可见范围、个人统计种子值
- 客户 CRUD 链：增→查→改→跟进→删→404 全链路，以及跨角色的数据隔离
- 商机阶段：新建后改阶段，阶段默认成交概率自动带入
- 订单状态机与回款：合法/非法状态流转、取消路径、多次回款后 paid_amount 后端聚合
- AI 五接口：rule-mock 降级结果结构、monkeypatch 打桩后的 llm 链路、无 Key 时 llm_client 行为
- Excel 导入导出：导出表头与行数、导入成功/跳过计数与错误行号、非 Excel 文件拒绝
- 到期提醒：跟进/商机/未付款订单三类提醒齐全且含已逾期项
- 删除校验：有引用的部门禁止删除、空部门可删、禁止删除自己、普通用户可删
注意：用例共用同一会话级数据库且按文件顺序执行，后段用例的部分断言
（如销售可见客户数）依赖前段用例已完成其增删动作，不要随意调换顺序。
"""
import io

import openpyxl
import pytest

XLSX_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- 登录与权限范围 ----------
def test_login_ok(client, sales_h):
    """登录成功链路：用 sales_h 令牌请求 GET /api/auth/me，断言 200 且返回的
    用户名、角色与种子账号 sales 一致（证明登录换令牌与令牌鉴权都通）。"""
    r = client.get("/api/auth/me", headers=sales_h)
    assert r.status_code == 200
    assert r.json()["username"] == "sales"
    assert r.json()["role_code"] == "sales"


def test_login_wrong_password(client):
    """错密码登录：POST /api/auth/login 用错误密码，断言返回 401，不发令牌。"""
    r = client.post("/api/auth/login", json={"username": "sales", "password": "wrong"})
    assert r.status_code == 401


def test_no_token_401(client):
    """未登录访问受保护接口：不带任何请求头请求 GET /api/customers，断言 401。"""
    assert client.get("/api/customers").status_code == 401


def test_scope_sales_vs_manager(client, sales_h, manager_h, admin_h):
    """三角色数据范围：同查 GET /api/customers，断言销售只看自己名下 5 个、
    经理看本部门全部 6 个；GET /api/users 仅管理员可访问（200 且共 3 个
    种子用户），销售访问断言 403。"""
    s = client.get("/api/customers", headers=sales_h).json()
    m = client.get("/api/customers", headers=manager_h).json()
    assert s["total"] == 5  # 销售只看自己名下
    assert m["total"] == 6  # 经理看本部门全部
    users = client.get("/api/users", headers=admin_h)
    assert users.status_code == 200 and len(users.json()) == 3
    assert client.get("/api/users", headers=sales_h).status_code == 403


def test_stats_personal_seed_values(client, sales_h):
    """个人统计的种子基准值：GET /api/stats/personal（销售视角），断言客户数 5、
    销售额 56200.0、转化率 0.1667 与种子数据精确对齐——统计口径一变此用例即红。"""
    r = client.get("/api/stats/personal", headers=sales_h).json()
    assert r["customer_count"] == 5
    assert r["sales_amount"] == 56200.0
    assert r["conversion_rate"] == 0.1667


# ---------- 客户 CRUD 链 ----------
def test_customer_crud_chain(client, sales_h):
    """客户全生命周期链：POST 新建 → GET 查到 → PUT 改等级生效 → POST 加一条
    跟进 → GET 跟进列表恰好 1 条且内容对 → DELETE 删除 → 再 GET 断言 404。"""
    r = client.post("/api/customers", headers=sales_h,
                    json={"name": "测试客户", "company": "测试公司", "level": "普通", "tags": ["测试"]})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert client.get(f"/api/customers/{cid}", headers=sales_h).json()["name"] == "测试客户"
    r = client.put(f"/api/customers/{cid}", headers=sales_h,
                   json={"name": "测试客户改", "company": "测试公司", "level": "重要", "tags": ["测试"]})
    assert r.json()["level"] == "重要"
    r = client.post(f"/api/customers/{cid}/follows", headers=sales_h,
                    json={"content": "电话沟通", "next_time": "2026-12-01T10:00:00"})
    assert r.status_code == 200
    follows = client.get(f"/api/customers/{cid}/follows", headers=sales_h).json()
    assert len(follows) == 1 and follows[0]["content"] == "电话沟通"
    assert client.delete(f"/api/customers/{cid}", headers=sales_h).status_code == 200
    assert client.get(f"/api/customers/{cid}", headers=sales_h).status_code == 404


def test_customer_scope_isolation(client, sales_h, manager_h):
    """跨角色数据隔离：经理列表里能查到只归经理名下的客户（郑总），但销售用
    其 ID 直接请求 GET /api/customers/{id} 必须返回 404（不可见即不存在，
    而不是 403，避免泄露他人客户是否存在）。"""
    # 经理名下客户（郑总）销售不可见
    items = client.get("/api/customers", headers=manager_h).json()["items"]
    mgr_only = [c for c in items if c["name"] == "郑总"]
    assert mgr_only
    assert client.get(f"/api/customers/{mgr_only[0]['id']}", headers=sales_h).status_code == 404


# ---------- 商机阶段 ----------
def test_opportunity_stage_flow(client, sales_h, sales_customer_id):
    """商机阶段流转：POST 在销售客户名下新建商机（初次接触）→ PUT 改阶段为
    “方案报价”，断言阶段生效且该阶段的默认成交概率 50 被自动带入 → DELETE 清理。"""
    r = client.post("/api/opportunities", headers=sales_h,
                    json={"customer_id": sales_customer_id, "title": "测试商机", "stage": "初次接触", "amount": 1000})
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    r = client.put(f"/api/opportunities/{oid}/stage", headers=sales_h, json={"stage": "方案报价"})
    assert r.status_code == 200
    assert r.json()["stage"] == "方案报价"
    assert r.json()["probability"] == 50  # 阶段默认概率自动带入
    assert client.delete(f"/api/opportunities/{oid}", headers=sales_h).status_code == 200


# ---------- 订单状态机 + 回款聚合 ----------
def _new_order(client, headers, customer_id, product_id=1, qty=1):
    """内部小工具（非用例）：POST /api/orders 建一笔订单并断言成功，返回订单
    JSON；默认商品 1、数量 1。供下面三个订单用例共用，免重复样板代码。"""
    r = client.post("/api/orders", headers=headers,
                    json={"customer_id": customer_id, "product_id": product_id, "quantity": qty})
    assert r.status_code == 200, r.text
    return r.json()


def test_order_state_machine_legal_and_illegal(client, sales_h, sales_customer_id):
    """订单状态机合法与非法流转：新建订单断言初始状态“待付款”、金额按商品
    单价算出 19800、已回款 0；非法路径（待付款跳过已付款直达已完成、
    不存在的状态值“已发货”、终态已完成再转已取消）全部断言 400，且跳级
    时报错文案含“不能从”；合法路径待付款→已付款→已完成逐步断言 200。"""
    o = _new_order(client, sales_h, sales_customer_id)
    assert o["status"] == "待付款" and o["amount"] == 19800 and o["paid_amount"] == 0
    # 非法：待付款 → 已完成（跳过已付款）
    r = client.put(f"/api/orders/{o['id']}/status", headers=sales_h, json={"status": "已完成"})
    assert r.status_code == 400 and "不能从" in r.json()["detail"]
    # 非法状态值
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已发货"}).status_code == 400
    # 合法：待付款 → 已付款 → 已完成
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已付款"}).status_code == 200
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已完成"}).status_code == 200
    # 终态不可流转
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已取消"}).status_code == 400


def test_order_cancel_path(client, sales_h, sales_customer_id):
    """订单取消路径：待付款订单可取消（200），但已取消是终态，再转已付款断言 400。"""
    o = _new_order(client, sales_h, sales_customer_id, product_id=4)
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已取消"}).status_code == 200
    assert client.put(f"/api/orders/{o['id']}/status", headers=sales_h,
                      json={"status": "已付款"}).status_code == 400


def test_payment_and_paid_amount_aggregation(client, sales_h, sales_customer_id):
    """回款登记与后端聚合：对一笔订单分两次 POST 回款（3000+2000），断言回款
    列表 2 条；再查订单列表与订单详情，断言 paid_amount 都已被后端聚合成
    5000（验证列表接口不再需要前端逐单查回款来拼金额）。"""
    o = _new_order(client, sales_h, sales_customer_id, product_id=2)
    r = client.post(f"/api/orders/{o['id']}/payments", headers=sales_h,
                    json={"amount": 3000, "method": "银行转账"})
    assert r.status_code == 200
    client.post(f"/api/orders/{o['id']}/payments", headers=sales_h, json={"amount": 2000})
    pays = client.get(f"/api/orders/{o['id']}/payments", headers=sales_h).json()
    assert len(pays) == 2
    # 列表接口后端聚合 paid_amount（前端不再逐单查回款）
    items = client.get("/api/orders", headers=sales_h).json()["items"]
    mine = [x for x in items if x["id"] == o["id"]][0]
    assert mine["paid_amount"] == 5000
    one = client.get(f"/api/orders/{o['id']}", headers=sales_h).json()
    assert one["paid_amount"] == 5000


# ---------- AI 五接口（rule-mock 降级 + llm 链路） ----------
def test_ai_five_rule_mock(client, sales_h, sales_customer_id):
    """AI 五接口的 rule-mock 降级结果（无 Key 环境）：依次请求画像/话术/潜力/
    周报/推荐，断言画像与话术的 source 都是 "rule-mock"、画像价值等级在
    高/中/低内且带 tags、话术含正文且邮件模板恰好 2 封、潜力分数在 0–100
    内且带建议、周报四段字段齐全、推荐恰好返回 3 条且每条带 reason。"""
    p = client.post("/api/ai/profile", headers=sales_h, json={"customer_id": sales_customer_id}).json()
    assert p["source"] == "rule-mock" and p["value_level"] in ("高", "中", "低") and "tags" in p
    s = client.post("/api/ai/script", headers=sales_h,
                    json={"customer_id": sales_customer_id, "scene": "首次跟进", "demand": "降本增效"}).json()
    assert s["source"] == "rule-mock" and s["talk_script"] and len(s["email_templates"]) == 2
    pot = client.post("/api/ai/potential", headers=sales_h, json={"customer_id": sales_customer_id}).json()
    assert 0 <= pot["potential_score"] <= 100 and "suggestion" in pot
    w = client.post("/api/ai/weekly-report", headers=sales_h, json={}).json()
    assert all(k in w for k in ("completed", "progress", "problems", "next_plan"))
    rec = client.post("/api/ai/recommend", headers=sales_h,
                      json={"customer_id": sales_customer_id, "top_n": 3}).json()
    assert len(rec["recommendations"]) == 3
    assert all("reason" in x for x in rec["recommendations"])


def test_ai_llm_chain_when_generate_returns(monkeypatch, client, sales_h, sales_customer_id):
    """AI 的 llm 通道：用 monkeypatch 把 llm_client.generate 换成返回固定
    JSON 的桩件，再请求画像接口，断言 source 变成 "llm" 且 tags、
    value_level 被模型返回值覆盖——证明双通道切换与 source 标记生效；
    用例结束后 monkeypatch 自动还原，不影响其他用例的 rule-mock 环境。"""
    import app.llm_client as lc
    monkeypatch.setattr(lc, "generate", lambda prompt, schema=None: {
        "tags": ["LLM标签"], "value_level": "高", "basis": "由桩件模拟的大模型返回"})
    p = client.post("/api/ai/profile", headers=sales_h, json={"customer_id": sales_customer_id}).json()
    assert p["source"] == "llm"
    assert p["value_level"] == "高" and p["tags"] == ["LLM标签"]


def test_llm_client_no_key_returns_none(monkeypatch):
    """llm_client 单元级行为（不经 HTTP）：删掉 LLM_API_KEY 后 generate()
    必须返回 None（这是触发 rule-mock 降级的前提）；_extract_json 能从
    带前后缀文字的内容里截出 JSON 对象，纯非 JSON 文本返回 None。"""
    import app.llm_client as lc
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert lc.generate("任意提示") is None
    assert lc._extract_json('前缀 {"a": 1} 后缀') == {"a": 1}
    assert lc._extract_json("不是JSON") is None


# ---------- Excel 导入导出 ----------
def test_excel_export(client, sales_h):
    """客户 Excel 导出：GET /api/customers/export（销售视角），断言 200 且
    Content-Type 为 xlsx；用 openpyxl 读回内容，断言表头为约定的 8 列，
    数据行恰好 5 行（与销售可见客户数一致，导出同样受数据范围约束）。"""
    r = client.get("/api/customers/export", headers=sales_h)
    assert r.status_code == 200
    assert XLSX_CT in r.headers["content-type"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    rows = list(wb.active.iter_rows(values_only=True))
    assert list(rows[0]) == ["姓名", "公司", "电话", "邮箱", "行业", "等级", "来源", "标签"]
    assert len(rows) - 1 == 5  # 销售可见 5 个客户


def test_excel_import_counts_and_errors(client, sales_h):
    """客户 Excel 导入的计数与报错：在内存里造一张两行数据的表（一行正常、
    一行姓名为空），POST /api/customers/import 后断言 created=1、
    skipped=1、错误行号为 3（表头占第 1 行）；再按关键字查列表确认正常行
    已入库；最后上传 .txt 冒充文件，断言接口以 400 拒绝非 Excel 文件。"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["姓名", "公司", "电话", "邮箱", "行业", "等级", "来源", "标签"])
    ws.append(["导入客户甲", "甲公司", "13800000000", "", "零售", "普通", "导入", "新导入、测试"])
    ws.append(["", "无名公司", "", "", "", "", "", ""])  # 姓名为空 → 跳过并报错
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    r = client.post("/api/customers/import", headers=sales_h,
                    files={"file": ("import.xlsx", buf, XLSX_CT)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 1 and body["skipped"] == 1
    assert body["errors"][0]["row"] == 3
    found = client.get("/api/customers", headers=sales_h, params={"keyword": "导入客户甲"}).json()
    assert found["total"] == 1
    assert client.post("/api/customers/import", headers=sales_h,
                       files={"file": ("x.txt", io.BytesIO(b"hi"), "text/plain")}).status_code == 400


# ---------- 到期提醒 ----------
def test_reminders_cover_three_types(client, sales_h):
    """到期提醒三类型齐全：GET /api/reminders（销售视角），断言跟进（follow)、
    商机（opportunity)、未付款订单（unpaid_order）三类计数都 ≥1（与种子
    数据的到期设置对应），items 里的类型集合恰好就是这三类，且跟进类中
    存在已逾期（overdue）的条目。"""
    r = client.get("/api/reminders", headers=sales_h)
    assert r.status_code == 200
    body = r.json()
    assert body["counts"]["follow"] >= 1       # 种子：1 条已到期 + 1 条 2 天内
    assert body["counts"]["opportunity"] >= 1  # 种子：2 个商机预计成交在 7 天内
    assert body["counts"]["unpaid_order"] >= 1  # 种子：1 笔待付款订单
    types = {i["type"] for i in body["items"]}
    assert types == {"follow", "opportunity", "unpaid_order"}
    assert any(i["overdue"] for i in body["items"] if i["type"] == "follow")


# ---------- 删除校验 ----------
def test_delete_dept_with_refs_blocked(client, admin_h):
    """删除校验一：仍有成员/数据引用的种子部门禁止删除——管理员 DELETE
    /api/depts/{id} 断言 400，且报错文案含“仍有”。"""
    depts = client.get("/api/depts", headers=admin_h).json()
    seed_dept = depts[0]
    r = client.delete(f"/api/depts/{seed_dept['id']}", headers=admin_h)
    assert r.status_code == 400 and "仍有" in r.json()["detail"]


def test_delete_empty_dept_ok(client, admin_h):
    """删除校验二：新建一个无任何引用的空部门后立即删除，断言 200——与上一
    用例对照，证明拦截针对的是“有引用”而非一律禁止删部门。"""
    r = client.post("/api/depts", headers=admin_h, json={"name": "临时空部门"})
    did = r.json()["id"]
    assert client.delete(f"/api/depts/{did}", headers=admin_h).status_code == 200


def test_delete_self_blocked_and_normal_user_delete_ok(client, admin_h):
    """删除校验三：管理员删除自己必须被拦（400，避免把自己锁出系统）；新建
    一个临时普通用户后删除则应成功（200）——一拦一放对照验证用户删除校验。"""
    me = client.get("/api/auth/me", headers=admin_h).json()
    assert client.delete(f"/api/users/{me['id']}", headers=admin_h).status_code == 400
    roles = client.get("/api/roles", headers=admin_h).json()
    sales_role = [x for x in roles if x["code"] == "sales"][0]
    r = client.post("/api/users", headers=admin_h, json={
        "username": "tmpuser", "password": "tmp123456", "real_name": "临时用户",
        "role_id": sales_role["id"], "dept_id": me["dept_id"]})
    assert r.status_code == 200, r.text
    assert client.delete(f"/api/users/{r.json()['id']}", headers=admin_h).status_code == 200


def test_manager_manages_own_dept_staff(client, admin_h, manager_h):
    """经理的用户管理边界：能建/改/删本部门销售专员，但越不过角色与部门。

    对照验证四件事：
    1) 经理看用户列表只拿本部门（所有行 dept_id 等于本人部门）；
    2) 经理建销售专员成功，且部门被强制落回本部门（忽略伪造的 dept_id）；
    3) 经理建/改管理员或经理账号一律 403（防自建高权限账号提权）；
    4) 经理删管理员 403。
    """
    me = client.get("/api/auth/me", headers=manager_h).json()
    users = client.get("/api/users", headers=manager_h)
    assert users.status_code == 200
    assert all(u["dept_id"] == me["dept_id"] for u in users.json())

    roles_admin = client.get("/api/roles", headers=admin_h).json()
    admin_role = [x for x in roles_admin if x["code"] == "admin"][0]
    mgr_role = [x for x in roles_admin if x["code"] == "manager"][0]
    sales_role = [x for x in roles_admin if x["code"] == "sales"][0]

    # 经理的角色下拉只应有销售专员一种
    assert [r["code"] for r in client.get("/api/roles", headers=manager_h).json()] == ["sales"]

    # 越权：建管理员角色账号被拦
    r = client.post("/api/users", headers=manager_h, json={
        "username": "mgrtry1", "password": "pass1234", "real_name": "越权尝试",
        "role_id": admin_role["id"], "dept_id": me["dept_id"]})
    assert r.status_code == 403

    # 正常：建本部门销售专员，部门被强制覆盖为经理所在部门
    r = client.post("/api/users", headers=manager_h, json={
        "username": "mgrtry2", "password": "pass1234", "real_name": "新销售",
        "role_id": sales_role["id"], "dept_id": 999})
    assert r.status_code == 200, r.text
    new_uid = r.json()["id"]
    assert r.json()["dept_id"] == me["dept_id"]

    # 越权：把员工提升为经理被拦
    r = client.put(f"/api/users/{new_uid}", headers=manager_h, json={
        "username": "mgrtry2", "real_name": "新销售", "role_id": mgr_role["id"],
        "dept_id": me["dept_id"]})
    assert r.status_code == 403

    # 越权：改管理员资料被拦
    admin_id = [u for u in users.json() if u["role_code"] == "admin"][0]["id"]
    r = client.put(f"/api/users/{admin_id}", headers=manager_h, json={
        "username": "admin", "real_name": "被改", "role_id": admin_role["id"],
        "dept_id": me["dept_id"]})
    assert r.status_code == 403
    assert client.delete(f"/api/users/{admin_id}", headers=manager_h).status_code == 403

    # 正常：改资料、删人
    r = client.put(f"/api/users/{new_uid}", headers=manager_h, json={
        "username": "mgrtry2", "real_name": "改名后", "role_id": sales_role["id"],
        "dept_id": me["dept_id"]})
    assert r.status_code == 200 and r.json()["real_name"] == "改名后"
    assert client.delete(f"/api/users/{new_uid}", headers=manager_h).status_code == 200


def test_input_validation(client, sales_h, sales_customer_id):
    """基础数据校验：脏数据在进业务逻辑前就被 422 挡下。

    覆盖四类：新密码过短、客户手机号格式非法、下单数量为 0、回款金额为负。
    """
    assert client.put("/api/auth/password", headers=sales_h,
                      json={"old_password": "sales123", "new_password": "123"}).status_code == 422
    assert client.put(f"/api/customers/{sales_customer_id}", headers=sales_h,
                      json={"name": "张三", "phone": "abc"}).status_code == 422
    products = client.get("/api/products", headers=sales_h).json()
    r = client.post("/api/orders", headers=sales_h, json={
        "customer_id": sales_customer_id, "product_id": products[0]["id"], "quantity": 0})
    assert r.status_code == 422
    r = client.post("/api/orders", headers=sales_h, json={
        "customer_id": sales_customer_id, "product_id": products[0]["id"], "quantity": 1})
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    assert client.post(f"/api/orders/{oid}/payments", headers=sales_h,
                       json={"amount": -1}).status_code == 422
    # 清理刚建的订单，避免影响后续统计类断言
    client.delete(f"/api/orders/{oid}", headers=sales_h)
