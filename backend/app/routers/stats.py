"""看板统计路由模块：负责个人业绩、部门业绩、转化漏斗、商机阶段分布、
月度趋势五组只读统计接口。

在系统中的位置：为前端数据看板供数，前缀 /api/stats，不写任何数据。
口径要点：销售额只统计已付款与已完成订单（见 PAID）；个人接口只看本人，
其余接口按数据范围过滤（admin 全部、manager 本部门、sales 仅自己名下），
部门接口另有特殊的成员维度口径，见该函数说明。
"""
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, Opportunity, Order, User
from ..security import get_current_user, scope_filter

router = APIRouter(prefix="/api/stats", tags=["看板统计"])
# 销售额口径：只有真正付过款的订单（已付款、已完成）计入，待付款/已取消不算业绩
PAID = ("已付款", "已完成")
STAGES = ["初次接触", "需求确认", "方案报价", "合同签订", "成交", "流失"]


def _sum_orders(orders):
    """按 PAID 口径汇总一组成交金额，保留两位小数。"""
    return round(sum(o.amount for o in orders if o.status in PAID), 2)


@router.get("/personal")
def personal(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """个人业绩统计（只统计当前用户本人名下的数据，与角色无关）。

    HTTP 方法与路径：GET /api/stats/personal。
    权限要求：任意已登录角色。
    返回值：客户数、订单数、销售额（PAID 口径）、商机数、成交商机数、
    商机转化率（成交数/商机总数，无商机时为 0，避免除零）。
    """
    # 这里不用 scope_filter：个人看板永远只看自己，连 admin 也不例外
    orders = db.query(Order).filter(Order.owner_id == user.id).all()
    opps = db.query(Opportunity).filter(Opportunity.owner_id == user.id).all()
    customers = db.query(Customer).filter(Customer.owner_id == user.id).count()
    won = sum(1 for o in opps if o.stage == "成交")
    return {
        "user_id": user.id, "real_name": user.real_name,
        "customer_count": customers,
        "order_count": len(orders),
        "sales_amount": _sum_orders(orders),
        "opportunity_count": len(opps),
        "won_count": won,
        "conversion_rate": round(won / len(opps), 4) if opps else 0,
    }


@router.get("/department")
def department(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """部门业绩统计：按成员逐人汇总订单数、销售额、客户数。

    HTTP 方法与路径：GET /api/stats/department。
    权限要求：任意已登录角色；成员范围按角色收窄——admin 取全部用户，
    manager/sales 只取本部门用户（实现方式是先定成员名单，再逐人按
    owner_id 聚合，而不是对业务表做 scope_filter）。
    返回值：{"dept_id", "members", "total_sales"}；dept_id 为当前用户所在部门，
    total_sales 为所列成员销售额之和。
    口径（审计#19，注释与实现已统一）：admin 时 members 为全公司全部成员
    的逐人明细（前端标题宜理解为全公司口径），manager/sales 时为本部门
    成员明细；不再有「汇总为一行」之类的旧说法。
    """
    # 成员名单先行圈定：admin 全部用户，manager/sales 仅本部门用户
    members_q = db.query(User)
    if user.role.code != "admin":
        members_q = members_q.filter(User.dept_id == user.dept_id)
    members = members_q.all()
    rows = []
    for m in members:
        orders = db.query(Order).filter(Order.owner_id == m.id).all()
        rows.append({
            "user_id": m.id, "real_name": m.real_name, "dept_id": m.dept_id,
            "order_count": len(orders), "sales_amount": _sum_orders(orders),
            "customer_count": db.query(Customer).filter(Customer.owner_id == m.id).count(),
        })
    return {"dept_id": user.dept_id, "members": rows,
            "total_sales": round(sum(r["sales_amount"] for r in rows), 2)}


@router.get("/conversion")
def conversion(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """转化漏斗统计：客户→商机→订单→成交的各环节数量与转化率。

    HTTP 方法与路径：GET /api/stats/conversion。
    权限要求：任意已登录角色；客户、商机、订单都按其数据范围过滤。
    返回值：客户总数、有商机的客户数、有订单的客户数、商机总数、成交数，
    以及客户转商机率与商机赢单率（分母为 0 时返回 0）。
    """
    customers = scope_filter(db.query(Customer), Customer, user).all()
    opps = scope_filter(db.query(Opportunity), Opportunity, user).all()
    # 用集合去重：一名客户有多个商机/订单也只算一个「已转化客户」
    cust_with_opp = {o.customer_id for o in opps}
    cust_with_order = {o.customer_id for o in scope_filter(db.query(Order), Order, user).all()}
    won = sum(1 for o in opps if o.stage == "成交")
    total = len(customers)
    return {
        "customer_total": total,
        "with_opportunity": len(cust_with_opp),
        "with_order": len(cust_with_order),
        "opportunity_total": len(opps),
        "won_total": won,
        "customer_to_opportunity_rate": round(len(cust_with_opp) / total, 4) if total else 0,
        "opportunity_win_rate": round(won / len(opps), 4) if opps else 0,
    }


@router.get("/opportunity-stage")
def opportunity_stage(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """商机阶段分布：六个阶段各自的商机数量与金额合计（漏斗图数据）。

    HTTP 方法与路径：GET /api/stats/opportunity-stage。
    权限要求：任意已登录角色；商机按其数据范围过滤。
    返回值：{"items"}，固定按 STAGES 顺序输出六行，无商机的阶段也占一行
    （数量 0、金额 0），保证前端漏斗形状稳定。
    """
    opps = scope_filter(db.query(Opportunity), Opportunity, user).all()
    # 先按六个阶段铺好空桶，再逐个累加，避免某阶段无数据时前端漏行
    data = {s: {"stage": s, "count": 0, "amount": 0.0} for s in STAGES}
    for o in opps:
        if o.stage in data:
            data[o.stage]["count"] += 1
            data[o.stage]["amount"] += o.amount
    return {"items": [{**v, "amount": round(v["amount"], 2)} for v in data.values()]}


@router.get("/monthly-trend")
def monthly_trend(months: int = 6, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """月度趋势：最近 N 个月每月的销售额（PAID 口径）与新增商机数。

    HTTP 方法与路径：GET /api/stats/monthly-trend。
    权限要求：任意已登录角色；订单、商机按其数据范围过滤。
    关键参数：months 要回溯的月份数，默认 6。
    返回值：{"items"}，按月份从旧到新排列，无数据的月份补 0，
    保证前端折线图横轴连续。
    """
    orders = scope_filter(db.query(Order), Order, user).all()
    opps = scope_filter(db.query(Opportunity), Opportunity, user).all()
    today = datetime.now()
    keys = []
    # 从当前月往前推 months 个月，跨年时月份借位（<=0 则 +12、年份 -1）
    for i in range(months - 1, -1, -1):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        keys.append(f"{y:04d}-{m:02d}")
    sales = defaultdict(float)
    opp_cnt = defaultdict(int)
    for o in orders:
        if o.status in PAID:
            sales[o.created_at.strftime("%Y-%m")] += o.amount
    for o in opps:
        opp_cnt[o.created_at.strftime("%Y-%m")] += 1
    return {"items": [{"month": k, "sales_amount": round(sales.get(k, 0.0), 2),
                       "opportunity_count": opp_cnt.get(k, 0)} for k in keys]}
