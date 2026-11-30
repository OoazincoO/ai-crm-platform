"""审计 30 条优化的回归测试（2026-11-30 新增，与 test_api.py 的 20 个原用例互补）。

运行：cd backend && .venv/bin/python -m pytest tests/ -q
与原用例共用 conftest 的会话级临时库与种子账号；本文件用例全部自带
数据（自建客户/商品/用户），不依赖原用例的执行结果，文件内按顺序执行。
覆盖：#1 令牌版本、#2 刷新续期、#4 跟进改删、#5 删客户校验、#6 导入判重、
#7 标签聚合、#8/#9 商机阶段校验与概率联动、#10 流失原因、#11/#13 回款与
数量校验、#12 付清自动流转与未回款额、#14 下架禁下单、#15 订单删除、
#16 删商品校验、#22 推荐混排、#23 成员名单权限、#26 改用户自保、
#27 删用户查数据、#29 订单号随机后缀。
"""
import io

import openpyxl

XLSX_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _mk_customer(client, headers, name="审计客户", **kw):
    """内部小工具：建一个客户并返回其 id（字段可经 kw 覆盖）。"""
    body = {"name": name, "company": "审计公司", "level": "普通", "tags": []}
    body.update(kw)
    r = client.post("/api/customers", headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _mk_order(client, headers, customer_id, product_id=1, qty=1):
    """内部小工具：建一笔订单并返回其 JSON。"""
    r = client.post("/api/orders", headers=headers,
                    json={"customer_id": customer_id, "product_id": product_id, "quantity": qty})
    assert r.status_code == 200, r.text
    return r.json()


def _role_id(client, admin_h, code):
    """内部小工具：按 code 查角色 id。"""
    roles = client.get("/api/roles", headers=admin_h).json()
    return [x for x in roles if x["code"] == code][0]["id"]


def _mk_user(client, admin_h, username, role_code="sales", password="tmp123456"):
    """内部小工具：管理员建一个用户，返回其 id。"""
    me = client.get("/api/auth/me", headers=admin_h).json()
    r = client.post("/api/users", headers=admin_h, json={
        "username": username, "password": password, "real_name": f"测试{username}",
        "role_id": _role_id(client, admin_h, role_code), "dept_id": me["dept_id"]})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _login(client, username, password):
    """内部小工具：登录并返回请求头。"""
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- #1 令牌版本 + #2 刷新续期 ----------
def test_token_version_and_refresh(client, admin_h):
    """#1/#2：新建用户登录拿到令牌 → /auth/refresh 换新令牌可用 →
    改密后旧令牌（含刷新出的）一律 401，新密码可重新登录。"""
    _mk_user(client, admin_h, "tvuser", password="tvpass123")
    h1 = _login(client, "tvuser", "tvpass123")
    assert client.get("/api/auth/me", headers=h1).status_code == 200
    # 刷新续期：新令牌可正常鉴权
    r = client.post("/api/auth/refresh", headers=h1)
    assert r.status_code == 200 and r.json()["access_token"]
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=h2).status_code == 200
    # 改密：令牌版本 +1，此前全部令牌失效
    r = client.put("/api/auth/password", headers=h2,
                   json={"old_password": "tvpass123", "new_password": "tvpass456"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=h1).status_code == 401
    assert client.get("/api/auth/me", headers=h2).status_code == 401
    assert client.get("/api/auth/me", headers=_login(client, "tvuser", "tvpass456")).status_code == 200


# ---------- #4 跟进记录改删 ----------
def test_follow_update_and_delete(client, sales_h):
    """#4：销售给自己客户加跟进 → PUT 改内容与下次时间生效 → DELETE 后列表为空。"""
    cid = _mk_customer(client, sales_h, name="跟进改删客户")
    r = client.post(f"/api/customers/{cid}/follows", headers=sales_h, json={"content": "初版内容"})
    fid = r.json()["id"]
    r = client.put(f"/api/customers/{cid}/follows/{fid}", headers=sales_h,
                   json={"content": "改后内容", "next_time": "2027-01-05T09:00:00"})
    assert r.status_code == 200 and r.json()["content"] == "改后内容"
    assert client.delete(f"/api/customers/{cid}/follows/{fid}", headers=sales_h).status_code == 200
    assert client.get(f"/api/customers/{cid}/follows", headers=sales_h).json() == []


# ---------- #5 删客户关联校验 ----------
def test_delete_customer_with_refs_blocked(client, sales_h):
    """#5：名下有商机的客户、有订单的客户，DELETE 都被 400 拦下并列明关联类型。"""
    cid = _mk_customer(client, sales_h, name="有关联商机客户")
    r = client.post("/api/opportunities", headers=sales_h,
                    json={"customer_id": cid, "title": "关联商机", "stage": "初次接触", "amount": 100})
    assert r.status_code == 200, r.text
    r = client.delete(f"/api/customers/{cid}", headers=sales_h)
    assert r.status_code == 400 and "商机" in r.json()["detail"]
    cid2 = _mk_customer(client, sales_h, name="有关联订单客户")
    _mk_order(client, sales_h, cid2)
    r = client.delete(f"/api/customers/{cid2}", headers=sales_h)
    assert r.status_code == 400 and "订单" in r.json()["detail"]


# ---------- #6 导入判重 ----------
def test_import_dedupe(client, sales_h):
    """#6：同一行客户导入两次——第一次 created=1，第二次 created=0、
    skipped=1 且原因含「重复」。"""
    def make_buf():
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["姓名", "公司", "电话", "邮箱", "行业", "等级", "来源", "标签"])
        ws.append(["判重客户", "判重公司", "13911112222", "", "零售", "普通", "导入", "判重"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf

    r = client.post("/api/customers/import", headers=sales_h,
                    files={"file": ("dup.xlsx", make_buf(), XLSX_CT)})
    assert r.json()["created"] == 1
    r = client.post("/api/customers/import", headers=sales_h,
                    files={"file": ("dup.xlsx", make_buf(), XLSX_CT)})
    body = r.json()
    assert body["created"] == 0 and body["skipped"] == 1
    assert "重复" in body["errors"][0]["reason"]


# ---------- #7 标签聚合与多标签筛选 ----------
def test_tags_endpoint_and_multi_filter(client, sales_h):
    """#7：/api/customers/tags 聚合出种子与新建客户的标签；
    列表 tag 参数逗号分隔多标签时命中任一即返回。"""
    _mk_customer(client, sales_h, name="标签客户", tags=["审计标签X"])
    items = client.get("/api/customers/tags", headers=sales_h).json()["items"]
    assert "审计标签X" in items and "老客户" in items  # 老客户为种子客户张总的标签
    r = client.get("/api/customers", headers=sales_h, params={"tag": "老客户,成长型"})
    names = [c["name"] for c in r.json()["items"]]
    assert "张总" in names and "刘经理" in names


# ---------- #8/#9 商机阶段校验与概率联动 + #10 流失原因 ----------
def test_opportunity_put_stage_guard_prob_link_and_lose_reason(client, sales_h, sales_customer_id):
    """#8：PUT 写非法阶段 400；#9：PUT 改阶段且概率未动 → 按新阶段默认
    概率刷新，显式改概率则尊重请求值；#10：/stage 推进流失可存流失原因。"""
    r = client.post("/api/opportunities", headers=sales_h,
                    json={"customer_id": sales_customer_id, "title": "校验商机", "stage": "初次接触", "amount": 1000})
    oid = r.json()["id"]
    base = {"customer_id": sales_customer_id, "title": "校验商机", "amount": 1000,
            "expected_close_date": None}
    r = client.put(f"/api/opportunities/{oid}", headers=sales_h,
                   json={**base, "stage": "瞎写阶段", "probability": 10})
    assert r.status_code == 400
    # 阶段变、概率与原值相同（10）→ 联动刷新为方案报价默认 50
    r = client.put(f"/api/opportunities/{oid}", headers=sales_h,
                   json={**base, "stage": "方案报价", "probability": 10})
    assert r.status_code == 200 and r.json()["probability"] == 50
    # 阶段变、概率显式改成 33 → 尊重请求值
    r = client.put(f"/api/opportunities/{oid}", headers=sales_h,
                   json={**base, "stage": "合同签订", "probability": 33})
    assert r.status_code == 200 and r.json()["probability"] == 33
    # 流失原因随 /stage 保存，概率归 0
    r = client.put(f"/api/opportunities/{oid}/stage", headers=sales_h,
                   json={"stage": "流失", "lose_reason": "预算不足"})
    assert r.status_code == 200
    assert r.json()["lose_reason"] == "预算不足" and r.json()["probability"] == 0
    assert client.delete(f"/api/opportunities/{oid}", headers=sales_h).status_code == 200


# ---------- #11/#13 回款与数量校验 + #12 自动流转/未回款额 ----------
def test_payment_guards_and_auto_transition(client, sales_h, sales_customer_id):
    """#11/#13：数量为负/零建单 422；回款负数 422、超额 400 且文案含
    「剩余应收」、终态订单回款 400；#12：付清后自动流转已付款、
    unpaid_amount 归零。"""
    assert client.post("/api/orders", headers=sales_h,
                       json={"customer_id": sales_customer_id, "product_id": 1, "quantity": -3}).status_code == 422
    assert client.post("/api/orders", headers=sales_h,
                       json={"customer_id": sales_customer_id, "product_id": 1, "quantity": 0}).status_code == 422
    o = _mk_order(client, sales_h, sales_customer_id, product_id=4)  # 金额 5000
    assert client.post(f"/api/orders/{o['id']}/payments", headers=sales_h,
                       json={"amount": -100}).status_code == 422
    r = client.post(f"/api/orders/{o['id']}/payments", headers=sales_h, json={"amount": 5001})
    assert r.status_code == 400 and "剩余应收" in r.json()["detail"]
    # 部分回款 2000：未回款额 3000，不自动流转
    assert client.post(f"/api/orders/{o['id']}/payments", headers=sales_h,
                       json={"amount": 2000}).status_code == 200
    one = client.get(f"/api/orders/{o['id']}", headers=sales_h).json()
    assert one["status"] == "待付款" and one["unpaid_amount"] == 3000
    # 付清剩余 3000：自动流转已付款，未回款归零
    assert client.post(f"/api/orders/{o['id']}/payments", headers=sales_h,
                       json={"amount": 3000}).status_code == 200
    one = client.get(f"/api/orders/{o['id']}", headers=sales_h).json()
    assert one["status"] == "已付款" and one["paid_amount"] == 5000 and one["unpaid_amount"] == 0
    # 终态订单禁回款：取消一笔新订单后登记回款 → 400
    o2 = _mk_order(client, sales_h, sales_customer_id, product_id=4)
    assert client.put(f"/api/orders/{o2['id']}/status", headers=sales_h,
                      json={"status": "已取消"}).status_code == 200
    assert client.post(f"/api/orders/{o2['id']}/payments", headers=sales_h,
                       json={"amount": 100}).status_code == 400


# ---------- #14 下架禁下单 + #16 删商品校验 ----------
def test_product_off_shelf_and_delete_guard(client, admin_h, sales_h, sales_customer_id):
    """#14：商品下架后下单 400（文案含「下架」）；#16：被订单引用过的
    商品删除 400，无引用的可正常删除。"""
    r = client.post("/api/products", headers=admin_h,
                    json={"name": "审计临时商品", "category": "测试", "price": 100, "status": 1})
    pid = r.json()["id"]
    # 先下单一次（制造引用），再验证删商品被拦
    _mk_order(client, sales_h, sales_customer_id, product_id=pid)
    r = client.delete(f"/api/products/{pid}", headers=admin_h)
    assert r.status_code == 400 and "订单" in r.json()["detail"]
    # 下架后禁下单
    r = client.put(f"/api/products/{pid}", headers=admin_h,
                   json={"name": "审计临时商品", "category": "测试", "price": 100, "status": 0})
    assert r.status_code == 200
    r = client.post("/api/orders", headers=sales_h,
                    json={"customer_id": sales_customer_id, "product_id": pid, "quantity": 1})
    assert r.status_code == 400 and "下架" in r.json()["detail"]
    # 无引用商品可删
    r = client.post("/api/products", headers=admin_h,
                    json={"name": "审计可删商品", "category": "测试", "price": 1, "status": 1})
    assert client.delete(f"/api/products/{r.json()['id']}", headers=admin_h).status_code == 200


# ---------- #15 订单删除规则 ----------
def test_order_delete_rules(client, sales_h, sales_customer_id):
    """#15：待付款无回款订单可删（删后 404）；已有回款的订单删除 400。"""
    o = _mk_order(client, sales_h, sales_customer_id, product_id=4)
    assert client.delete(f"/api/orders/{o['id']}", headers=sales_h).status_code == 200
    assert client.get(f"/api/orders/{o['id']}", headers=sales_h).status_code == 404
    o2 = _mk_order(client, sales_h, sales_customer_id, product_id=4)
    assert client.post(f"/api/orders/{o2['id']}/payments", headers=sales_h,
                       json={"amount": 100}).status_code == 200
    assert client.delete(f"/api/orders/{o2['id']}", headers=sales_h).status_code == 400


# ---------- #22 推荐混排 ----------
def test_recommend_mix_includes_renewal(client, sales_h):
    """#22：客户已购商品 1 后，规则推荐 top_n=3 必须包含商品 1，
    且其理由含「续费」——续费名额不再被未购商品挤掉。"""
    cid = _mk_customer(client, sales_h, name="续费推荐客户")
    _mk_order(client, sales_h, cid, product_id=1)
    r = client.post("/api/ai/recommend", headers=sales_h, json={"customer_id": cid, "top_n": 3})
    recs = r.json()["recommendations"]
    assert r.json()["source"] == "rule-mock" and len(recs) == 3
    renewal = [x for x in recs if x["product_id"] == 1]
    assert renewal and "续费" in renewal[0]["reason"]


# ---------- #23 成员名单权限 ----------
def test_dept_members_scope(client, admin_h, manager_h, sales_h):
    """#23：sales 的成员名单只有自己；manager 含本部门的经理与销售；
    admin 名单不少于种子三人；名单内均为启用账号。"""
    s = client.get("/api/dept-members", headers=sales_h).json()
    assert len(s) == 1 and s[0]["username"] == "sales"
    m = client.get("/api/dept-members", headers=manager_h).json()
    names = {u["username"] for u in m}
    assert {"manager", "sales"} <= names and all(u["status"] == 1 for u in m)
    a = client.get("/api/dept-members", headers=admin_h).json()
    assert len(a) >= 3


# ---------- #26 改用户自保 ----------
def test_update_user_self_protection(client, admin_h):
    """#26：管理员把自己改成 sales 角色、或把自己禁用，都被 400 拦下。"""
    me = client.get("/api/auth/me", headers=admin_h).json()
    base = {"username": "admin", "real_name": "管理员", "dept_id": me["dept_id"], "status": 1}
    r = client.put(f"/api/users/{me['id']}", headers=admin_h,
                   json={**base, "role_id": _role_id(client, admin_h, "sales")})
    assert r.status_code == 400
    r = client.put(f"/api/users/{me['id']}", headers=admin_h,
                   json={**base, "role_id": _role_id(client, admin_h, "admin"), "status": 0})
    assert r.status_code == 400


# ---------- #27 删用户查名下数据 ----------
def test_delete_user_with_business_data_blocked(client, admin_h):
    """#27：名下挂着客户的用户删除被 400 拦下（文案含数量与「客户」）；
    清掉客户后可正常删除。"""
    uid = _mk_user(client, admin_h, "bizowner")
    cid = _mk_customer(client, admin_h, name="他人名下客户", owner_id=uid)
    r = client.delete(f"/api/users/{uid}", headers=admin_h)
    assert r.status_code == 400 and "客户" in r.json()["detail"]
    assert client.delete(f"/api/customers/{cid}", headers=admin_h).status_code == 200
    assert client.delete(f"/api/users/{uid}", headers=admin_h).status_code == 200


# ---------- #29 订单号随机后缀 ----------
def test_order_no_has_random_suffix(client, sales_h, sales_customer_id):
    """#29：新订单号为 ORD + 13 位毫秒时间戳 + 4 位随机后缀，共 20 字符。"""
    o = _mk_order(client, sales_h, sales_customer_id, product_id=4)
    assert o["order_no"].startswith("ORD") and len(o["order_no"]) == 20
