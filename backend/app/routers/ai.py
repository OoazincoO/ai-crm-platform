"""AI 路由模块：负责五组 AI 赋能接口——客户画像、销售话术、潜力评估、
个人周报、产品推荐。

在系统中的位置：本模块是前端与 ai_service 之间的薄适配层，前缀 /api/ai；
具体生成逻辑在 ai_service 中：已接入真实大模型（OpenAI 兼容协议，
见 llm_client），模型不可用时自动降级规则模拟，结果以 source 字段
区分（llm / rule-mock），本层不关心走哪条通道。每次调用都会把入参
与结果存入 AIRecord 留痕，便于后续查看历史生成记录。
涉及客户的接口都先过 get_visible_customer，保证 AI 功能也不能越过数据范围。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import ai_service
from ..database import get_db
from ..models import AIRecord, User
from ..schemas import AIProfileIn, AIPotentialIn, AIRecommendIn, AIScriptIn, AIWeeklyIn
from ..security import get_current_user
from .customers import get_visible_customer

router = APIRouter(prefix="/api/ai", tags=["AI功能"])


def _save(db, user, customer_id, ai_type, payload, result):
    """统一留痕：把一次 AI 调用的入参与结果写入 AIRecord 后再返回结果。

    五个接口共用此函数，保证记录口径一致：谁调用（user_id）、针对哪个客户
    （customer_id，可为空，如周报）、哪类功能（ai_type）、原始入参
    （input_json）与序列化后的结果文本（output_text）。
    """
    rec = AIRecord(user_id=user.id, customer_id=customer_id, ai_type=ai_type,
                   input_json=payload, output_text=ai_service.dump(result))
    db.add(rec)
    db.commit()
    return result


@router.post("/profile")
def ai_profile(body: AIProfileIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """生成客户画像。

    HTTP 方法与路径：POST /api/ai/profile。
    权限要求：任意已登录角色；目标客户须在其可见范围内，否则返回 404。
    关键参数：body.customer_id 目标客户 id。
    返回值：ai_service.profile 的生成结果（结构以其实现为准），并留痕。
    """
    c = get_visible_customer(db, user, body.customer_id)
    return _save(db, user, c.id, "profile", body.model_dump(), ai_service.profile(db, c))


@router.post("/script")
def ai_script(body: AIScriptIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """生成销售话术。

    HTTP 方法与路径：POST /api/ai/script。
    权限要求：任意已登录角色；若传了 customer_id，该客户须在其可见范围内，
    否则返回 404；不传客户则生成通用话术（客户参数为 None）。
    关键参数：body.scene 使用场景、body.demand 客户需求、body.customer_id 可选。
    返回值：ai_service.script 的生成结果，并留痕。
    """
    # 客户可选：传了才做可见性校验，没传就按无客户上下文生成
    c = get_visible_customer(db, user, body.customer_id) if body.customer_id else None
    return _save(db, user, body.customer_id, "script", body.model_dump(),
                 ai_service.script(db, c, body.scene, body.demand))


@router.post("/potential")
def ai_potential(body: AIPotentialIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """评估客户潜力。

    HTTP 方法与路径：POST /api/ai/potential。
    权限要求：任意已登录角色；目标客户须在其可见范围内，否则返回 404。
    关键参数：body.customer_id 目标客户 id。
    返回值：ai_service.potential 的生成结果，并留痕。
    """
    c = get_visible_customer(db, user, body.customer_id)
    return _save(db, user, c.id, "potential", body.model_dump(), ai_service.potential(db, c))


@router.post("/weekly-report")
def ai_weekly(body: AIWeeklyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """生成个人工作周报。

    HTTP 方法与路径：POST /api/ai/weekly-report。
    权限要求：任意已登录角色默认生成自己的周报；为他人生成时按角色收窄——
    sales 不允许（403），manager 只能给本部门成员生成（跨部门 403），
    admin 不受部门限制；目标用户不存在返回 404。
    关键参数：body.user_id 可选，目标用户 id，不传或等于本人即生成自己的。
    返回值：ai_service.weekly_report 的生成结果，并留痕（不关联客户）。
    """
    target = user
    if body.user_id and body.user_id != user.id:
        # 给别人生成周报等于看别人的工作数据，必须按数据范围逐级校验
        if user.role.code == "sales":
            raise HTTPException(status_code=403, detail="销售只能生成自己的周报")
        target = db.get(User, body.user_id)
        if not target:
            raise HTTPException(status_code=404, detail="用户不存在")
        if user.role.code == "manager" and target.dept_id != user.dept_id:
            raise HTTPException(status_code=403, detail="经理只能看本部门成员周报")
    return _save(db, user, None, "weekly-report", body.model_dump(), ai_service.weekly_report(db, target))


@router.post("/recommend")
def ai_recommend(body: AIRecommendIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """为客户生成产品推荐。

    HTTP 方法与路径：POST /api/ai/recommend。
    权限要求：任意已登录角色；目标客户须在其可见范围内，否则返回 404。
    关键参数：body.customer_id 目标客户 id、body.top_n 推荐条数。
    返回值：ai_service.recommend 的生成结果，并留痕。
    """
    c = get_visible_customer(db, user, body.customer_id)
    return _save(db, user, c.id, "recommend", body.model_dump(),
                 ai_service.recommend(db, c, body.top_n))
