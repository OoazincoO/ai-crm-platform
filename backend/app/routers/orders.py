"""订单路由模块：负责订单的创建、查询、状态流转与回款记录。

在系统中的位置：订单是商机成交后的履约与回款载体，前缀 /api/orders；
订单金额由后端按商品单价×数量计算，已回款金额由后端按回款记录聚合得出，
这两项都不信任前端传值。数据范围同客户模块：admin 全部、manager 本部门、
sales 仅自己名下。
"""
import random
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, Payment, Product, User
from ..schemas import OrderIn, OrderOut, OrderStatusIn, PaymentIn, PaymentOut
from ..security import can_access, get_current_user, scope_filter
from .customers import get_visible_customer

router = APIRouter(prefix="/api/orders", tags=["订单"])
# 订单状态全集：改状态时先校验目标值在此集合内，再校验流转是否合法
STATUSES = ["待付款", "已付款", "已完成", "已取消"]
# 订单状态机：终态（已完成/已取消）不可再流转；同状态重复提交视为幂等放行
TRANSITIONS = {
    "待付款": {"已付款", "已取消"},
    "已付款": {"已完成", "已取消"},
    "已完成": set(),
    "已取消": set(),
}


def get_visible_order(db: Session, user: User, oid: int) -> Order:
    """按 id 取订单并校验可见范围，规则同 get_visible_customer。

    不存在与无权访问统一返回 404，避免泄露他人订单是否存在。
    """
    o = db.get(Order, oid)
    if not o or not can_access(user, o.owner_id, o.dept_id):
        raise HTTPException(status_code=404, detail="订单不存在或无权访问")
    return o


def _paid_map(db: Session, order_ids) -> dict:
    """一次聚合查询算出多笔订单的已回款金额，避免逐单查询的 N+1。"""
    if not order_ids:
        return {}
    rows = (db.query(Payment.order_id, func.coalesce(func.sum(Payment.amount), 0.0))
            .filter(Payment.order_id.in_(order_ids))
            .group_by(Payment.order_id).all())
    return {oid: round(total, 2) for oid, total in rows}


def _out(db: Session, o: Order) -> OrderOut:
    """把单笔订单转成 OrderOut 并回填已回款/未回款金额。

    paid_amount 不落在订单表上，而是每次都从 Payment 表聚合，
    保证新增回款后立刻反映、且不会与回款明细对不上；
    unpaid_amount（审计#12）= 订单金额 - 已回款，随同一口径算出。
    """
    out = OrderOut.model_validate(o)
    out.paid_amount = _paid_map(db, [o.id]).get(o.id, 0.0)
    out.unpaid_amount = round(o.amount - out.paid_amount, 2)
    return out


@router.get("")
def list_orders(status: str = "", page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """分页查询当前用户可见范围内的订单列表（审计#15）。

    HTTP 方法与路径：GET /api/orders。
    权限要求：任意已登录角色；数据范围由 scope_filter 限定
    （admin 全部、manager 本部门、sales 仅自己名下）。
    关键参数：status 可选按状态精确过滤；page 页码、size 每页条数（1–200）。
    返回值：{"total", "page", "size", "items"}，total 为过滤后的总条数，
    每项为带 paid_amount / unpaid_amount 的 OrderOut。
    """
    q = scope_filter(db.query(Order), Order, user)
    if status:
        q = q.filter(Order.status == status)
    total = q.count()
    items = q.order_by(Order.id.desc()).offset((page - 1) * size).limit(size).all()
    # 列表页一次性批量聚合本页订单的已回款，避免逐单查询（见 _paid_map）
    paid = _paid_map(db, [o.id for o in items])
    out_items = []
    for o in items:
        out = OrderOut.model_validate(o)
        out.paid_amount = paid.get(o.id, 0.0)
        out.unpaid_amount = round(o.amount - out.paid_amount, 2)  # 未回款额（审计#12）
        out_items.append(out)
    return {"total": total, "page": page, "size": size, "items": out_items}


@router.post("", response_model=OrderOut)
def create_order(body: OrderIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """新建订单。

    HTTP 方法与路径：POST /api/orders。
    权限要求：任意已登录角色；所属客户必须在其可见范围内，否则返回 404；
    商品必须存在，否则返回 400。
    关键参数：body 为 OrderIn（客户、商品、数量、可选负责人）。
    金额由后端用商品当前单价×数量计算并保留两位小数，不接受前端传金额，
    防止改价下单。订单号 = ORD + 毫秒时间戳 + 4 位随机后缀（审计#29，
    避免同毫秒连点撞唯一约束报 500）。
    返回值：新建订单的 OrderOut（paid_amount 此时为 0）。
    """
    get_visible_customer(db, user, body.customer_id)
    product = db.get(Product, body.product_id)
    if not product:
        raise HTTPException(status_code=400, detail="商品不存在")
    # 下架商品禁下单（审计#14）：status 非 1 视为下架，与 AI 推荐只推在售商品的口径统一
    if product.status != 1:
        raise HTTPException(status_code=400, detail=f"商品「{product.name}」已下架，不能下单")
    owner_id = body.owner_id or user.id
    owner = db.get(User, owner_id)
    o = Order(
        order_no=f"ORD{int(time.time() * 1000)}{random.randint(0, 9999):04d}",
        customer_id=body.customer_id, product_id=body.product_id,
        owner_id=owner_id, dept_id=owner.dept_id if owner else user.dept_id,
        quantity=body.quantity, amount=round(product.price * body.quantity, 2),
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return _out(db, o)


@router.delete("/{oid}")
def delete_order(oid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """删除订单（审计#15）：仅「待付款且无任何回款记录」的订单可删。

    HTTP 方法与路径：DELETE /api/orders/{oid}。
    权限要求：任意已登录角色，且订单须在其可见范围内，否则返回 404。
    误建的订单不必再靠「取消」冒充真实取消单污染取消率口径；已进入
    履约/回款流程的订单一律 400，要求走状态机取消。删除时该订单的
    回款记录本就为空，无级联数据需要处理。
    返回值：{"msg": "已删除"}。
    """
    o = get_visible_order(db, user, oid)
    if o.status != "待付款":
        raise HTTPException(status_code=400, detail=f"订单已是「{o.status}」，不能删除；如需终止请走取消流程")
    n_pay = db.query(Payment).filter(Payment.order_id == oid).count()
    if n_pay:
        raise HTTPException(status_code=400, detail=f"订单已有 {n_pay} 笔回款记录，不能删除")
    db.delete(o)
    db.commit()
    return {"msg": "已删除"}


@router.get("/{oid}", response_model=OrderOut)
def get_order(oid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查看单个订单详情（含已回款金额）。

    HTTP 方法与路径：GET /api/orders/{oid}。
    权限要求：任意已登录角色，但订单须在其可见范围内，否则返回 404。
    返回值：该订单的 OrderOut。
    """
    return _out(db, get_visible_order(db, user, oid))


@router.put("/{oid}/status", response_model=OrderOut)
def update_status(oid: int, body: OrderStatusIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """修改订单状态（订单状态机的唯一入口）。

    HTTP 方法与路径：PUT /api/orders/{oid}/status。
    权限要求：任意已登录角色，且订单须在其可见范围内，否则返回 404。
    关键参数：body.status 目标状态，必须在 STATUSES 内且符合 TRANSITIONS
    流转表：待付款→已付款/已取消、已付款→已完成/已取消，
    已完成与已取消是终态不可再流转；目标与当前相同则幂等放行、不写库。
    不合法时返回 400 并在 detail 里列出合法的下一步。
    返回值：更新后的 OrderOut。
    """
    if body.status not in STATUSES:
        raise HTTPException(status_code=400, detail=f"状态必须是 {STATUSES} 之一")
    o = get_visible_order(db, user, oid)
    # 同状态重复提交直接返回现状：前端重试不会报错，也不会重复写库
    if body.status != o.status:
        allowed = TRANSITIONS.get(o.status, set())
        if body.status not in allowed:
            nxt = "、".join(sorted(allowed)) if allowed else "无（已是终态）"
            raise HTTPException(
                status_code=400,
                detail=f"订单状态不能从「{o.status}」直接流转到「{body.status}」，合法的下一步：{nxt}")
        o.status = body.status
        db.commit()
        db.refresh(o)
    return _out(db, o)


@router.get("/{oid}/payments", response_model=list[PaymentOut])
def list_payments(oid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查询某订单的回款记录列表。

    HTTP 方法与路径：GET /api/orders/{oid}/payments。
    权限要求：任意已登录角色，且订单须在其可见范围内，否则返回 404。
    返回值：PaymentOut 列表（数据库默认顺序，代码未额外排序）。
    """
    # 先校验订单可见性，避免借回款列表绕过订单的数据范围隔离
    get_visible_order(db, user, oid)
    return db.query(Payment).filter(Payment.order_id == oid).all()


@router.post("/{oid}/payments", response_model=PaymentOut)
def add_payment(oid: int, body: PaymentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """给某订单新增一笔回款记录（回款三连校验，审计#11）。

    HTTP 方法与路径：POST /api/orders/{oid}/payments。
    权限要求：任意已登录角色，且订单须在其可见范围内，否则返回 404。
    关键参数：body 为 PaymentIn（金额等回款字段）。
    校验（paid_amount 是看板/提醒/AI 的共同口径，必须在写入侧守住）：
    1. 金额为正——由 PaymentIn.amount 的 gt=0 在 schema 层拦截（422）；
    2. 终态订单（已完成/已取消）禁止再登记回款（400）；
    3. 累计已回款 + 本次金额不得超过订单金额（400，detail 给出剩余应收）。
    回款联动（审计#12）：登记后累计回款达到订单金额且订单仍为「待付款」
    时，自动流转到「已付款」，避免钱已付清还天天被待付款提醒催。
    返回值：新建的 PaymentOut。
    """
    o = get_visible_order(db, user, oid)
    if o.status in ("已完成", "已取消"):
        raise HTTPException(status_code=400, detail=f"订单已是「{o.status}」终态，不能再登记回款")
    paid = _paid_map(db, [oid]).get(oid, 0.0)
    remaining = round(o.amount - paid, 2)
    if round(paid + body.amount, 2) > o.amount:
        raise HTTPException(status_code=400,
                            detail=f"回款超额：订单金额 {o.amount} 元，已回款 {paid} 元，剩余应收 {remaining} 元，本次最多可登记 {remaining} 元")
    p = Payment(order_id=oid, **body.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    # 回款联动（审计#12）：付清且仍待付款 → 自动流转「已付款」（合法流转方向）
    if o.status == "待付款" and round(paid + body.amount, 2) >= o.amount:
        o.status = "已付款"
        db.commit()
    return p
