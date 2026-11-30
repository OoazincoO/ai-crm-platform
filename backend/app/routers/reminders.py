"""到期提醒（加分项）：汇总三类待办，按当前用户数据范围过滤。

1. follow：跟进记录 next_time 已到期或 3 天内到期
2. opportunity：商机预计成交日在 7 天内（或已过期）且未成交/未流失
3. unpaid_order：状态为待付款的订单
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, FollowLog, Opportunity, Order, User
from ..security import get_current_user, scope_filter

router = APIRouter(prefix="/api/reminders", tags=["到期提醒"])


def _item(type_, title, detail, related_id, due: datetime, now: datetime):
    """把一类待办统一组装成前端可直接渲染的提醒条目。

    三类提醒（跟进/商机/订单）字段结构不同，用同一结构输出前端才好合并展示；
    days_left 按日期（不按时刻）计算剩余天数，overdue 表示是否已逾期。
    """
    days = (due.date() - now.date()).days
    return {
        "type": type_, "title": title, "detail": detail,
        "related_id": related_id,
        "due_date": due.strftime("%Y-%m-%d %H:%M") if due else None,
        "days_left": days, "overdue": days < 0,
    }


@router.get("")
def list_reminders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """汇总当前用户的三类到期提醒（判定口径见模块 docstring）。

    HTTP 方法与路径：GET /api/reminders。
    权限要求：任意已登录角色；三类数据都先按其数据范围过滤
    （admin 全部、manager 本部门、sales 仅自己名下），不会提醒到别人的待办。
    返回值：{"total", "counts", "items"}；counts 为三类各自条数，
    items 已按到期时间升序合并排序（无到期时间的排最后）。
    """
    now = datetime.now()
    items = []

    # 跟进记录本身没有 owner/dept 字段，只能先取可见客户 id 集合再反查跟进，
    # 这是跟进提醒实现数据隔离的关键一步
    cust_ids = [c.id for c in scope_filter(db.query(Customer), Customer, user).all()]
    if cust_ids:
        # 只取每客户「最新一条带 next_time 的跟进」生成提醒（审计#18）：
        # 先按客户聚合出带 next_time 的最大跟进 id，再只对这些记录套用到期
        # 窗口——旧约定被更新的跟进覆盖后自动消退，不再永远躺在待办里；
        # 窗口口径不变：已到期或 3 天内到期才提醒
        latest_ids = [r[0] for r in (db.query(func.max(FollowLog.id))
                                     .filter(FollowLog.customer_id.in_(cust_ids),
                                             FollowLog.next_time.isnot(None))
                                     .group_by(FollowLog.customer_id).all())]
        follows = []
        if latest_ids:
            follows = (db.query(FollowLog)
                       .filter(FollowLog.id.in_(latest_ids),
                               FollowLog.next_time <= now + timedelta(days=3))
                       .order_by(FollowLog.next_time).all())
        cust_names = {c.id: c.name for c in db.query(Customer).filter(Customer.id.in_(cust_ids)).all()}
        for f in follows:
            items.append(_item(
                "follow", f"跟进提醒：{cust_names.get(f.customer_id, '')}",
                f"上次跟进：{f.content}", f.customer_id, f.next_time, now))

    # 商机提醒窗口为 7 天（含已过期）；已成交/流失的商机已终结，不再提醒
    opps = (scope_filter(db.query(Opportunity), Opportunity, user)
            .filter(Opportunity.stage.notin_(["成交", "流失"]),
                    Opportunity.expected_close_date.isnot(None),
                    Opportunity.expected_close_date <= now + timedelta(days=7))
            .order_by(Opportunity.expected_close_date).all())
    for o in opps:
        items.append(_item(
            "opportunity", f"商机预计成交：{o.title}",
            f"当前阶段 {o.stage}，金额 {o.amount} 元", o.id, o.expected_close_date, now))

    # 待付款订单没有单独的到期日字段，用下单时间充当 due（越早下单越靠前催）
    orders = (scope_filter(db.query(Order), Order, user)
              .filter(Order.status == "待付款").order_by(Order.created_at).all())
    for o in orders:
        items.append(_item(
            "unpaid_order", f"订单待付款：{o.order_no}",
            f"订单金额 {o.amount} 元，请跟进回款", o.id, o.created_at, now))

    # 三类合并后按到期字符串升序排，让最紧急的排在最前；无日期的用 9999 垫底
    items.sort(key=lambda x: (x["due_date"] or "9999"))
    counts = {"follow": 0, "opportunity": 0, "unpaid_order": 0}
    for it in items:
        counts[it["type"]] += 1
    return {"total": len(items), "counts": counts, "items": items}
