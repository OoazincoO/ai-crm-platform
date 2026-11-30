"""种子数据：首次启动且用户表为空时写入。演示账号见 README。"""
# 本模块由 main.py 的启动钩子调用：造出三角色演示账号、一个部门、
# 四个产品、六个客户及配套的跟进记录、商机、订单与回款，让系统首次
# 运行就有完整可演示的数据；时间字段普遍用「当前时间减若干天」回填，
# 是为了让统计图表和到期提醒一打开就有像样的历史数据与临期样本。
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .models import (Customer, Dept, FollowLog, Opportunity, Order, Payment,
                     Product, Role, User)
from .security import hash_password


def seed(db: Session):
    """向空数据库写入全套种子演示数据（由 main.on_startup 调用）。

    幂等保证：只要用户表里已有任意记录就直接返回，所以每次启动都会
    调用本函数，但只有第一次真正写数据，不会重复造号或覆盖用户改动。
    写入顺序按外键依赖排：先角色、部门，再用户（用户依赖角色与部门），
    然后回填部门负责人，最后依次造产品、客户、跟进、商机、订单与回款；
    中途多次 flush 是为了先拿到自增主键 id 供后续记录引用，最终统一
    commit 一次提交，避免写一半留下残缺数据。

    演示账号（密码即用户名后缀）：admin/admin123、manager/manager123、
    sales/sales123，分别对应超级管理员、部门经理、销售专员三角色。

    Args:
        db: 数据库会话，由启动钩子创建并负责关闭，本函数只负责用它写数据。
    """
    # 幂等闸门：已有用户说明不是首次启动，什么都不做
    if db.query(User).first():
        return
    # 先造三角色：code 是权限判断的依据，permissions_json 是各角色的权限点清单，
    # admin 用 ["*"] 表示拥有全部权限
    roles = {}
    for name, code, perms in [
        ("超级管理员", "admin", ["*"]),
        ("部门经理", "manager", ["customer", "opportunity", "order", "stats", "ai"]),
        ("销售专员", "sales", ["customer", "opportunity", "order", "stats", "ai"]),
    ]:
        r = Role(name=name, code=code, permissions_json=perms)
        db.add(r)
        db.flush()  # 先刷入拿到角色 id，下面建用户时要引用
        roles[code] = r

    # 只造一个部门：演示数据全部同属「销售一部」，这样 manager 的
    # 「本部门可见」范围正好覆盖全部客户/商机/订单，方便课堂演示对比三角色视角
    dept = Dept(name="销售一部")
    db.add(dept)
    db.flush()

    # 三个演示账号与三角色一一对应；密码统一经 hash_password 哈希后入库，
    # 与真实注册走同一路径，库里不出现明文密码
    admin = User(username="admin", password_hash=hash_password("admin123"),
                 real_name="管理员", role_id=roles["admin"].id, dept_id=dept.id)
    manager = User(username="manager", password_hash=hash_password("manager123"),
                   real_name="王经理", role_id=roles["manager"].id, dept_id=dept.id)
    sales = User(username="sales", password_hash=hash_password("sales123"),
                 real_name="李销售", role_id=roles["sales"].id, dept_id=dept.id)
    db.add_all([admin, manager, sales])
    db.flush()
    dept.manager_id = manager.id  # 用户建好后才能回填部门负责人（负责人本身也是用户）

    # 四个产品覆盖软件服务/AI服务/实施服务三类，价格即后面订单金额的计算基数
    products = [
        Product(name="企业版CRM年费", category="软件服务", price=19800, description="客户管理全功能年费版"),
        Product(name="AI外呼套餐", category="AI服务", price=9800, description="智能外呼与话术分析"),
        Product(name="数据看板Pro", category="软件服务", price=6800, description="高级数据统计与报表"),
        Product(name="培训实施服务", category="实施服务", price=5000, description="上门培训与实施落地"),
    ]
    db.add_all(products)
    db.flush()

    now = datetime.now()
    # 六个客户：行业、等级、来源各不相同，且录入时间从 160 天前到 10 天前
    # 错开分布，让客户统计与增长类图表有可看的走势；前五个归 sales 负责、
    # 最后一个归 manager，演示时能直观对比两种角色的数据可见范围
    customers = [
        Customer(name="张总", company="广州明辉贸易", industry="零售", level="重要",
                 source="展会", tags_json=["老客户"], owner_id=sales.id, dept_id=dept.id,
                 created_at=now - timedelta(days=160)),
        Customer(name="刘经理", company="深圳云启科技", industry="互联网", level="重要",
                 source="转介绍", tags_json=["成长型"], owner_id=sales.id, dept_id=dept.id,
                 created_at=now - timedelta(days=120)),
        Customer(name="陈老板", company="佛山宏达制造", industry="制造业", level="普通",
                 source="官网", tags_json=[], owner_id=sales.id, dept_id=dept.id,
                 created_at=now - timedelta(days=80)),
        Customer(name="赵女士", company="东莞丽姿服饰", industry="服装", level="普通",
                 source="广告投放", tags_json=["新客户"], owner_id=sales.id, dept_id=dept.id,
                 created_at=now - timedelta(days=40)),
        Customer(name="吴主任", company="珠海康宁医疗", industry="医疗", level="潜在",
                 source="电话营销", tags_json=[], owner_id=sales.id, dept_id=dept.id,
                 created_at=now - timedelta(days=10)),
        Customer(name="郑总", company="中山华光照明", industry="制造业", level="普通",
                 source="展会", tags_json=["价格敏感"], owner_id=manager.id, dept_id=dept.id,
                 created_at=now - timedelta(days=60)),
    ]
    db.add_all(customers)
    db.flush()

    # 五条跟进记录挂在前四个客户名下；元组依次是（客户、跟进内容、
    # 跟进发生在几天前、下次跟进相对今天的偏移天数）
    # next_offset：下次跟进距今天数（负数=已到期），给到期提醒留演示数据
    for c, content, days, next_offset in [
        (customers[0], "上门拜访，确认续费意向", 5, -1),
        (customers[0], "发送年费续费报价单", 2, None),
        (customers[1], "演示AI外呼功能，客户感兴趣", 7, 2),
        (customers[2], "电话沟通需求，待内部评估", 15, None),
        (customers[3], "微信发送产品资料", 3, None),
    ]:
        # next_offset 为 None 表示这次没约下次跟进，next_time 就留空
        db.add(FollowLog(customer_id=c.id, user_id=sales.id, content=content,
                         follow_time=now - timedelta(days=days),
                         next_time=now + timedelta(days=next_offset) if next_offset is not None else None,
                         created_at=now - timedelta(days=days)))

    # 七个商机覆盖从「初次接触」到「成交」的多个阶段；元组依次是
    # （客户、标题、阶段、预计金额、成交概率、商机创建于几天前）
    opps = [
        (customers[0], "CRM年费续费", "成交", 19800, 100, 100),
        (customers[1], "AI外呼采购", "方案报价", 9800, 50, 45),
        (customers[1], "数据看板升级", "需求确认", 6800, 30, 70),
        (customers[2], "全套系统采购", "初次接触", 34600, 10, 25),
        (customers[3], "培训服务采购", "合同签订", 5000, 80, 6),
        (customers[4], "CRM试用转正式", "需求确认", 19800, 30, 4),
        (customers[5], "照明行业方案", "方案报价", 26600, 50, 55),
    ]
    close_in_days = {"AI外呼采购": 5, "培训服务采购": 3}  # 给到期提醒留演示数据
    for cust, title, stage, amount, prob, days in opps:
        # 只有最后一个客户的商机归 manager，其余都归 sales，与客户负责人保持一致
        owner = manager if cust is customers[5] else sales
        # 只有列在 close_in_days 里的两个商机设置预计成交日期（临近到期），
        # 其余留空——这样到期提醒里既有临期样本、又不会满屏都是提醒
        db.add(Opportunity(customer_id=cust.id, owner_id=owner.id, dept_id=dept.id,
                           title=title, stage=stage, amount=amount, probability=prob,
                           expected_close_date=(now + timedelta(days=close_in_days[title])
                                                if title in close_in_days else None),
                           created_at=now - timedelta(days=days)))

    # 七笔订单覆盖已完成/已付款/待付款/已取消四种状态；元组依次是
    # （客户、产品、数量、状态、下单于几天前），时间跨度拉开给统计图表用
    orders_spec = [
        (customers[0], products[0], 1, "已完成", 150),
        (customers[0], products[2], 1, "已完成", 95),
        (customers[1], products[1], 2, "已付款", 62),
        (customers[1], products[3], 1, "已完成", 33),
        (customers[2], products[3], 1, "待付款", 12),
        (customers[3], products[3], 1, "已付款", 5),
        (customers[0], products[1], 1, "已取消", 20),
    ]
    for i, (cust, prod, qty, status, days) in enumerate(orders_spec, 1):
        # 订单编号按 ORD2026 + 四位序号拼出，与真实下单的编号规则保持一致；
        # 金额按产品单价 × 数量算，不写死，保证与产品表价格对得上
        o = Order(order_no=f"ORD2026{i:04d}", customer_id=cust.id, product_id=prod.id,
                  owner_id=sales.id, dept_id=dept.id, quantity=qty,
                  amount=prod.price * qty, status=status,
                  created_at=now - timedelta(days=days))
        db.add(o)
        db.flush()  # 先拿到订单 id，下面挂回款记录要用
        # 只有已付款/已完成的订单才造一笔等额回款；待付款与已取消不造，
        # 这样回款统计里「应收 vs 已收」的差异演示得出来
        if status in ("已付款", "已完成"):
            db.add(Payment(order_id=o.id, amount=o.amount, method="银行转账",
                           pay_time=now - timedelta(days=days), remark="种子回款"))
    db.commit()  # 全部数据备齐后一次性提交，保证种子数据要么全有、要么全无
