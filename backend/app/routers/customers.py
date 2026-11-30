"""客户路由模块：负责客户的增删改查、跟进记录，以及客户 Excel 导入/导出。

在系统中的位置：客户是商机、订单、AI 功能共同的上游主数据，前缀 /api/customers；
本模块导出的 get_visible_customer 被商机、订单、AI 路由复用来做单条数据权限校验。
数据范围统一走 security.scope_filter / can_access：admin 看全部、manager 看本部门、
sales 只看自己名下（owner_id 等于本人）的数据。
"""
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, FollowLog, Opportunity, Order, User
from ..schemas import CustomerIn, CustomerOut, FollowIn, FollowOut
from ..security import can_access, get_current_user, scope_filter

router = APIRouter(prefix="/api/customers", tags=["客户"])


def get_visible_customer(db: Session, user: User, cid: int) -> Customer:
    """按 id 取客户并校验当前用户是否有权访问（供本模块及其他路由复用）。

    权限规则由 security.can_access 决定：admin 任意、manager 同部门、
    sales 仅本人名下。客户不存在与无权访问统一返回 404 而不是 403，
    这样无权者无法从状态码区分「客户不存在」和「客户存在但不属于我」。
    """
    c = db.get(Customer, cid)
    if not c or not can_access(user, c.owner_id, c.dept_id):
        raise HTTPException(status_code=404, detail="客户不存在或无权访问")
    return c


@router.get("")
def list_customers(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    keyword: str = "", tag: str = "",
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """分页查询当前用户可见范围内的客户列表。

    HTTP 方法与路径：GET /api/customers。
    权限要求：任意已登录角色；数据范围由 scope_filter 限定
    （admin 全部、manager 本部门、sales 仅自己名下）。
    关键参数：page 页码（从 1 起）、size 每页条数（1–100）、
    keyword 按姓名或公司模糊搜索、tag 按标签过滤（审计#7 起支持英文
    逗号分隔的多个标签，命中任一即保留）。
    返回值：{"total", "page", "size", "items"}，items 为 CustomerOut 列表。
    """
    # 先用 scope_filter 在 SQL 层收窄数据范围，后续过滤都只作用于可见数据
    q = scope_filter(db.query(Customer), Customer, user)
    if keyword:
        q = q.filter((Customer.name.like(f"%{keyword}%")) | (Customer.company.like(f"%{keyword}%")))
    items = q.order_by(Customer.id.desc()).all()
    # 标签存在 JSON 数组字段里，无法直接用 SQL 过滤，只能取出后在内存中筛
    if tag:
        wanted = [t.strip() for t in tag.split(",") if t.strip()]
        items = [c for c in items if any(t in (c.tags_json or []) for t in wanted)]
    total = len(items)
    # 分页也在内存中切片（因为标签过滤已把全量结果取回内存）
    items = items[(page - 1) * size: page * size]
    return {"total": total, "page": page, "size": size,
            "items": [CustomerOut.model_validate(c) for c in items]}


@router.get("/tags")
def list_customer_tags(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """聚合当前用户可见客户的全部标签（审计#7）。

    HTTP 方法与路径：GET /api/customers/tags（须定义在 /{cid} 之前，
    避免 "tags" 被当成客户 id 解析）。
    权限要求：任意已登录角色；聚合范围与客户列表一致（scope_filter）。
    返回值：{"items": [标签, ...]}，去重后按字典序排列，供前端筛选下拉。
    """
    items = scope_filter(db.query(Customer), Customer, user).all()
    tags = sorted({t for c in items for t in (c.tags_json or [])})
    return {"items": tags}


# 导入与导出共用同一套中文列名，保证「导出文件可直接改完再导入」往返一致
EXCEL_HEADERS = ["姓名", "公司", "电话", "邮箱", "行业", "等级", "来源", "标签"]
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/export")
def export_customers(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """导出当前用户可见范围内的客户为 xlsx（列与导入模板一致）。"""
    # openpyxl 只在本接口用到，延迟导入可避免其他接口背上其加载开销
    from openpyxl import Workbook

    # 导出同样受数据范围限制：只能导出自己有权看的客户，不能借导出绕过隔离
    items = scope_filter(db.query(Customer), Customer, user).order_by(Customer.id).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "客户"
    ws.append(EXCEL_HEADERS)
    for c in items:
        # 空值写空字符串、等级缺省写「普通」，与导入时的读取口径保持一致；
        # 标签数组用中文顿号拼成一格，导入时再按顿号/逗号拆回数组
        ws.append([c.name, c.company or "", c.phone or "", c.email or "",
                   c.industry or "", c.level or "普通", c.source or "",
                   "、".join(c.tags_json or [])])
    # 在内存中生成文件后以附件流返回，不落盘，避免临时文件残留
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf, media_type=XLSX_MEDIA,
        headers={"Content-Disposition": "attachment; filename=customers.xlsx"})


@router.post("/import")
async def import_customers(file: UploadFile = File(...),
                           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """按模板列（姓名/公司/电话/邮箱/行业/等级/来源/标签）批量导入客户。

    导入的客户负责人一律为当前用户；姓名为空的行跳过并记入 errors；
    按「姓名+公司+电话」判重（审计#6）：与库中已有客户或本文件前面
    行重复的，跳过并在 errors 里列明行号与原因，避免导出再导入翻倍造数。
    """
    from openpyxl import load_workbook

    # 先按扩展名拦截非 xlsx 文件，错误提示引导用户先用导出功能拿模板
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="只支持 .xlsx 文件，请先用导出功能下载模板")
    try:
        wb = load_workbook(io.BytesIO(await file.read()), read_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="文件无法解析，请确认是有效的 xlsx")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="文件为空")
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    # 按表头文字定位列号：用户调整列顺序也能导入；某列缺失时退回模板默认列序
    col = {}
    for name in EXCEL_HEADERS:
        col[name] = header.index(name) if name in header else EXCEL_HEADERS.index(name)

    def cell(row, name):
        # 统一取单元格文本：越界/空值都归一化为 None，方便后面用 or 给默认值
        i = col[name]
        v = row[i] if i < len(row) else None
        return str(v).strip() if v is not None and str(v).strip() else None

    created, errors = 0, []
    # 判重键集合（审计#6）：先装入全库已有客户的「姓名+公司+电话」，
    # 导入过程中每成功一行也加入，同一文件内的重复行同样能拦下
    seen_keys = {(c.name, c.company or "", c.phone or "")
                 for c in db.query(Customer).all()}
    # 数据从第 2 行开始（第 1 行是表头），行号按 Excel 实际行号报给用户便于定位
    for r_idx, row in enumerate(rows[1:], start=2):
        # 整行空白直接跳过，不计入错误（模板尾部常有空行）
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        name = cell(row, "姓名")
        # 姓名是唯一必填项：缺了只跳过该行并记录原因，其余行继续导入
        if not name:
            errors.append({"row": r_idx, "reason": "姓名为空"})
            continue
        # 判重（审计#6）：姓名+公司+电话三者全同视为同一客户，跳过并列明
        key = (name, cell(row, "公司") or "", cell(row, "电话") or "")
        if key in seen_keys:
            errors.append({"row": r_idx, "reason": f"重复客户：{name}（姓名+公司+电话已存在）"})
            continue
        seen_keys.add(key)
        # 标签兼容英文逗号与中文顿号两种分隔写法，统一拆成数组
        tags_raw = cell(row, "标签") or ""
        tags = [t.strip() for t in tags_raw.replace(",", "、").split("、") if t.strip()]
        db.add(Customer(
            name=name, company=cell(row, "公司"), phone=cell(row, "电话"),
            email=cell(row, "邮箱"), industry=cell(row, "行业"),
            level=cell(row, "等级") or "普通", source=cell(row, "来源"),
            tags_json=tags, owner_id=user.id, dept_id=user.dept_id))
        # 负责人与部门一律归导入者本人：导入不能把客户挂到别人名下
        created += 1
    # 全部行处理完一次性提交，坏行只记录不回滚整批
    db.commit()
    return {"created": created, "skipped": len(errors), "errors": errors}


@router.post("", response_model=CustomerOut)
def create_customer(body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """新建客户。

    HTTP 方法与路径：POST /api/customers。
    权限要求：任意已登录角色；但 sales 只能把客户建在自己名下，
    admin/manager 可通过 body.owner_id 指定其他负责人。
    关键参数：body 为 CustomerIn（姓名、公司、联系方式、等级、标签等），
    owner_id 不传时默认当前用户。
    返回值：新建客户的 CustomerOut；负责人不存在返回 400。
    """
    owner_id = body.owner_id or user.id
    owner = db.get(User, owner_id)
    if not owner:
        raise HTTPException(status_code=400, detail="负责人不存在")
    # 数据范围隔离在写入侧也要守住：销售不能替别人建客户，否则能绕过只看自己的限制
    if user.role.code == "sales" and owner_id != user.id:
        raise HTTPException(status_code=403, detail="销售只能新建自己名下的客户")
    c = Customer(
        name=body.name, company=body.company, phone=body.phone, email=body.email,
        industry=body.industry, level=body.level, source=body.source,
        tags_json=body.tags, owner_id=owner_id, dept_id=owner.dept_id,
    )
    # 客户的部门跟随负责人走：manager 的「本部门可见」按负责人部门判断才成立
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@router.get("/{cid}", response_model=CustomerOut)
def get_customer(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查看单个客户详情。

    HTTP 方法与路径：GET /api/customers/{cid}。
    权限要求：任意已登录角色，但客户须在其可见范围内，否则返回 404。
    返回值：该客户的 CustomerOut。
    """
    return get_visible_customer(db, user, cid)


@router.put("/{cid}", response_model=CustomerOut)
def update_customer(cid: int, body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """修改客户资料。

    HTTP 方法与路径：PUT /api/customers/{cid}。
    权限要求：任意已登录角色，且客户须在其可见范围内，否则返回 404。
    关键参数：body 为 CustomerIn；若传了 owner_id 且该负责人存在，
    会同时转移负责人并把客户部门同步为新负责人的部门。
    返回值：修改后的 CustomerOut。
    注意：本接口没有像新建时那样限制 sales 改派负责人给他人（以代码实际为准）。
    """
    c = get_visible_customer(db, user, cid)
    # 基础字段逐个覆盖；tags 字段在模型里叫 tags_json，需单独赋值
    for f in ("name", "company", "phone", "email", "industry", "level", "source"):
        setattr(c, f, getattr(body, f))
    c.tags_json = body.tags
    if body.owner_id:
        owner = db.get(User, body.owner_id)
        if owner:
            # 转负责人时部门必须跟着变，否则 manager 的部门范围过滤会错位
            c.owner_id, c.dept_id = owner.id, owner.dept_id
    db.commit()
    db.refresh(c)
    return c


@router.delete("/{cid}")
def delete_customer(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """删除客户（带关联校验，审计#5）。

    HTTP 方法与路径：DELETE /api/customers/{cid}。
    权限要求：任意已登录角色，且客户须在其可见范围内，否则返回 404。
    删除前校验：与删部门同一口径——客户名下只要还有商机或订单，
    就拒绝删除并返回 400，detail 逐项列出数量，要求先处理关联数据，
    避免留下孤儿订单/商机污染统计口径（如转化率超过 100%）。
    客户的跟进记录会随客户一并级联删除（见 models.Customer.follows）。
    返回值：{"msg": "已删除"}。
    """
    c = get_visible_customer(db, user, cid)
    refs = []
    n_opps = db.query(Opportunity).filter(Opportunity.customer_id == cid).count()
    n_orders = db.query(Order).filter(Order.customer_id == cid).count()
    if n_opps:
        refs.append(f"{n_opps} 个商机")
    if n_orders:
        refs.append(f"{n_orders} 笔订单")
    if refs:
        raise HTTPException(status_code=400,
                            detail=f"客户「{c.name}」名下仍有{'、'.join(refs)}，请先处理关联数据后再删除客户")
    db.delete(c)
    db.commit()
    return {"msg": "已删除"}


@router.get("/{cid}/follows", response_model=list[FollowOut])
def list_follows(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """查询某客户的跟进记录列表（按 id 倒序，最新在前）。

    HTTP 方法与路径：GET /api/customers/{cid}/follows。
    权限要求：任意已登录角色，且客户须在其可见范围内，否则返回 404。
    返回值：FollowOut 列表。
    """
    # 先校验客户可见性，避免借跟进列表绕过客户的数据范围隔离
    get_visible_customer(db, user, cid)
    return db.query(FollowLog).filter(FollowLog.customer_id == cid).order_by(FollowLog.id.desc()).all()


@router.post("/{cid}/follows", response_model=FollowOut)
def add_follow(cid: int, body: FollowIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """给某客户新增一条跟进记录。

    HTTP 方法与路径：POST /api/customers/{cid}/follows。
    权限要求：任意已登录角色，且客户须在其可见范围内，否则返回 404。
    关键参数：body.content 跟进内容、body.next_time 下次跟进时间
    （到期提醒模块会据 next_time 生成待办）。
    返回值：新建的 FollowOut，跟进人记为当前用户。
    """
    get_visible_customer(db, user, cid)
    log = FollowLog(customer_id=cid, user_id=user.id, content=body.content, next_time=body.next_time)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def _get_follow_for_edit(db: Session, user: User, cid: int, fid: int) -> FollowLog:
    """取一条可编辑/删除的跟进记录（审计#4）。

    先按客户可见性校验（不可见客户 404），记录不存在或不属于该客户
    同样 404；权限口径：跟进记录本人、客户负责人，或可见范围内的
    admin/manager 可以改删，其余返回 403。
    """
    c = get_visible_customer(db, user, cid)
    log = db.get(FollowLog, fid)
    if not log or log.customer_id != cid:
        raise HTTPException(status_code=404, detail="跟进记录不存在")
    if not (user.role.code in ("admin", "manager") or log.user_id == user.id or c.owner_id == user.id):
        raise HTTPException(status_code=403, detail="只能修改自己的跟进记录或自己负责客户的跟进记录")
    return log


@router.put("/{cid}/follows/{fid}", response_model=FollowOut)
def update_follow(cid: int, fid: int, body: FollowIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """修改一条跟进记录的内容与下次跟进时间（审计#4）。

    HTTP 方法与路径：PUT /api/customers/{cid}/follows/{fid}。
    权限要求：客户须可见，且须为记录本人/客户负责人/admin/manager。
    返回值：修改后的 FollowOut。
    """
    log = _get_follow_for_edit(db, user, cid, fid)
    log.content = body.content
    log.next_time = body.next_time
    db.commit()
    db.refresh(log)
    return log


@router.delete("/{cid}/follows/{fid}")
def delete_follow(cid: int, fid: int, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """删除一条跟进记录（审计#4），权限口径同修改接口。

    HTTP 方法与路径：DELETE /api/customers/{cid}/follows/{fid}。
    返回值：{"msg": "已删除"}。
    """
    log = _get_follow_for_edit(db, user, cid, fid)
    db.delete(log)
    db.commit()
    return {"msg": "已删除"}
