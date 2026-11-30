"""商机路由模块：负责销售商机的增删改查与阶段推进。

在系统中的位置：商机承接客户、通向订单，是销售漏斗的核心数据，
前缀 /api/opportunities。阶段与赢率的对应关系在本模块以常量维护，
统计模块的漏斗口径与此保持一致。
数据范围同客户模块：admin 全部、manager 本部门、sales 仅自己名下。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Opportunity, User
from ..schemas import OpportunityIn, OpportunityOut, StageIn
from ..security import can_access, get_current_user, scope_filter
from .customers import get_visible_customer

router = APIRouter(prefix="/api/opportunities", tags=["商机"])

# 商机阶段全集（有序）：新建与改阶段时只接受这六个值，其余一律 400
STAGES = ["初次接触", "需求确认", "方案报价", "合同签订", "成交", "流失"]
# 各阶段的默认赢率（百分比）：用户未自填赢率时按阶段自动带出
STAGE_PROB = {"初次接触": 10, "需求确认": 30, "方案报价": 50, "合同签订": 80, "成交": 100, "流失": 0}


def get_visible_opp(db: Session, user: User, oid: int) -> Opportunity:
    """按 id 取商机并校验可见范围，规则同 get_visible_customer。

    不存在与无权访问统一返回 404，避免泄露他人商机是否存在。
    """
    o = db.get(Opportunity, oid)
    if not o or not can_access(user, o.owner_id, o.dept_id):
        raise HTTPException(status_code=404, detail="商机不存在或无权访问")
    return o


@router.get("")
def list_opportunities(stage: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查询当前用户可见范围内的商机列表。

    HTTP 方法与路径：GET /api/opportunities。
    权限要求：任意已登录角色；数据范围由 scope_filter 限定
    （admin 全部、manager 本部门、sales 仅自己名下）。
    关键参数：stage 可选，按阶段精确过滤，不传则返回全部阶段。
    返回值：{"total", "items"}，items 为 OpportunityOut 列表（按 id 倒序）。
    """
    q = scope_filter(db.query(Opportunity), Opportunity, user)
    if stage:
        q = q.filter(Opportunity.stage == stage)
    items = q.order_by(Opportunity.id.desc()).all()
    return {"total": len(items), "items": [OpportunityOut.model_validate(o) for o in items]}


@router.post("", response_model=OpportunityOut)
def create_opportunity(body: OpportunityIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """新建商机。

    HTTP 方法与路径：POST /api/opportunities。
    权限要求：任意已登录角色；所属客户必须在其可见范围内，否则返回 404。
    关键参数：body 为 OpportunityIn（客户、标题、阶段、金额、预计成交日等）；
    stage 必须是 STAGES 之一，probability 不传时按阶段默认赢率填充，
    owner_id 不传时默认当前用户。
    返回值：新建商机的 OpportunityOut。
    注意：与客户新建不同，这里没有单独限制 sales 把负责人指定为他人
    （以代码实际为准），仅受「客户须可见」约束。
    """
    # 先校验客户可见性：不能给自己看不到的客户挂商机
    get_visible_customer(db, user, body.customer_id)
    if body.stage not in STAGES:
        raise HTTPException(status_code=400, detail=f"阶段必须是 {STAGES} 之一")
    owner_id = body.owner_id or user.id
    owner = db.get(User, owner_id)
    o = Opportunity(
        customer_id=body.customer_id, owner_id=owner_id, dept_id=owner.dept_id if owner else user.dept_id,
        title=body.title, stage=body.stage, amount=body.amount,
        # 赢率未填（或为 0）时用阶段默认赢率，保证漏斗统计有可用数值
        probability=body.probability or STAGE_PROB[body.stage],
        expected_close_date=body.expected_close_date,
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return o


@router.get("/{oid}", response_model=OpportunityOut)
def get_opportunity(oid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查看单个商机详情。

    HTTP 方法与路径：GET /api/opportunities/{oid}。
    权限要求：任意已登录角色，但商机须在其可见范围内，否则返回 404。
    返回值：该商机的 OpportunityOut。
    """
    return get_visible_opp(db, user, oid)


@router.put("/{oid}", response_model=OpportunityOut)
def update_opportunity(oid: int, body: OpportunityIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """修改商机的标题、阶段、金额、赢率与预计成交日。

    HTTP 方法与路径：PUT /api/opportunities/{oid}。
    权限要求：任意已登录角色，且商机须在其可见范围内，否则返回 404。
    关键参数：body 为 OpportunityIn（此处只取上述五个字段，
    不改所属客户与负责人）。
    阶段校验（审计#8）：与新建/改阶段接口同一口径，stage 必须是
    STAGES 之一，非法值 400——杜绝脏阶段让商机在看板与漏斗里蒸发。
    概率联动（审计#9）：阶段发生变化、且请求里的 probability 与原值
    相同（即前端没有显式改概率）时，按 STAGE_PROB 刷新为新阶段默认
    赢率；前端显式改了概率（与原值不同）则尊重请求值。不限制阶段
    流转顺序（与 /stage 接口保持一致）。
    返回值：修改后的 OpportunityOut。
    """
    if body.stage not in STAGES:
        raise HTTPException(status_code=400, detail=f"阶段必须是 {STAGES} 之一")
    o = get_visible_opp(db, user, oid)
    # 概率联动判定要在覆盖旧值之前做：先记下原阶段与原概率
    stage_changed = body.stage != o.stage
    probability_untouched = body.probability == o.probability
    o.title, o.stage, o.amount = body.title, body.stage, body.amount
    o.probability = (STAGE_PROB[body.stage] if stage_changed and probability_untouched
                     else body.probability)
    o.expected_close_date = body.expected_close_date
    # 流失原因（审计#10）：仅当阶段为「流失」时保留，其余阶段清空
    o.lose_reason = body.lose_reason if body.stage == "流失" else None
    db.commit()
    db.refresh(o)
    return o


@router.put("/{oid}/stage", response_model=OpportunityOut)
def update_stage(oid: int, body: StageIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """只推进/修改商机阶段（看板拖拽等场景的轻量接口）。

    HTTP 方法与路径：PUT /api/opportunities/{oid}/stage。
    权限要求：任意已登录角色，且商机须在其可见范围内，否则返回 404。
    关键参数：body.stage 目标阶段（必须是 STAGES 之一，否则 400）；
    body.probability 可选，自填赢率优先，未传时按目标阶段默认赢率刷新。
    返回值：修改后的 OpportunityOut。
    说明：这里只校验阶段取值合法，不限制流转顺序——任意阶段之间都可跳转，
    真正带流转校验的状态机在订单模块（orders.py 的 TRANSITIONS）。
    """
    if body.stage not in STAGES:
        raise HTTPException(status_code=400, detail=f"阶段必须是 {STAGES} 之一")
    o = get_visible_opp(db, user, oid)
    o.stage = body.stage
    # 赢率跟随阶段刷新，避免出现「已成交却只有 10% 赢率」这类自相矛盾的数据
    o.probability = body.probability if body.probability is not None else STAGE_PROB[body.stage]
    # 流失原因（审计#10）：推进到「流失」时保存前端弹窗填的原因（可为空），离开流失则清空
    o.lose_reason = body.lose_reason if body.stage == "流失" else None
    db.commit()
    db.refresh(o)
    return o


@router.delete("/{oid}")
def delete_opportunity(oid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """删除商机。

    HTTP 方法与路径：DELETE /api/opportunities/{oid}。
    权限要求：任意已登录角色，且商机须在其可见范围内，否则返回 404。
    返回值：{"msg": "已删除"}。删除前无额外关联校验（以代码实际为准）。
    """
    o = get_visible_opp(db, user, oid)
    db.delete(o)
    db.commit()
    return {"msg": "已删除"}
