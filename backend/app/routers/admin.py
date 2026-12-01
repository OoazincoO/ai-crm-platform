"""后台管理路由模块：负责角色查看，以及用户、部门的增删改查。

在系统中的位置：这是系统级配置入口，前缀 /api（接口分别为 /api/roles、
/api/users、/api/depts）。权限分两档：
- 用户管理：admin 管全部；manager 只管本部门员工（见各接口内的角色分支）；
- 部门管理与角色列表：仅 admin。
删除用户、删除部门前有专门的保护校验，见各删除函数说明。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, Dept, Opportunity, Order, Role, User
from ..schemas import DeptIn, DeptOut, RoleOut, UserIn, UserOut
from ..security import get_current_user, hash_password, require_roles
from .auth import user_out

router = APIRouter(prefix="/api", tags=["用户/部门/角色"])
# 全模块共用同一个管理员依赖：每个接口都挂它，避免漏挂导致越权
admin_only = require_roles("admin")
# 用户管理额外放开给部门经理：经理只能操作本部门、且只能管销售专员账号，
# 具体边界在每个接口内用 me.role.code 分支判断（部门与角色维护仍仅 admin）
admin_or_manager = require_roles("admin", "manager")


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """查询角色列表（供用户管理页的角色下拉框使用）。

    HTTP 方法与路径：GET /api/roles。
    权限要求：admin 或 manager。admin 拿到全部角色；manager 只拿到销售专员
    一种——经理无权给员工授予经理或管理员角色，下拉框直接不给这个选项，
    比让用户选完再报错体验更好，也和后端 create/update 的校验口径一致。
    返回值：RoleOut 列表。角色在本系统内只读，没有增删改接口。
    """
    if me.role.code == "admin":
        return db.query(Role).all()
    return db.query(Role).filter(Role.code == "sales").all()


@router.get("/dept-members", response_model=list[UserOut])
def dept_members(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """本部门成员名单（审计#23）：供 AI 周报等场景给非 admin 选人用。

    HTTP 方法与路径：GET /api/dept-members。
    权限要求：任意已登录角色（与仅 admin 可用的 /api/users 不同）；
    返回范围按角色收窄且只含启用账号：admin 全部成员、manager 本部门
    成员、sales 仅自己。周报接口本身另有跨部门校验，这里只负责给名单。
    返回值：UserOut 列表（含 role_code，不含密码哈希）。
    """
    if user.role.code == "admin":
        members = db.query(User).filter(User.status == 1).all()
    elif user.role.code == "manager":
        members = (db.query(User)
                   .filter(User.status == 1, User.dept_id == user.dept_id).all())
    else:  # sales 只能给自己生成周报，名单里只有自己
        members = [user]
    return [user_out(u) for u in members]


# ---- 用户 ----
@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """查询用户列表（不分页）。

    HTTP 方法与路径：GET /api/users。
    权限要求：admin 看全部用户；manager 只看本部门成员（dept_id 等于本人部门）。
    返回值：UserOut 列表（经 user_out 转换，含 role_code，不含密码哈希）。
    """
    q = db.query(User)
    if me.role.code != "admin":
        q = q.filter(User.dept_id == me.dept_id)
    return [user_out(u) for u in q.all()]


@router.post("/users", response_model=UserOut)
def create_user(body: UserIn, db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """新建用户账号。

    HTTP 方法与路径：POST /api/users。
    权限要求：admin 或 manager。manager 建号时强制落在本人部门，且角色只能是
    销售专员（防止经理自建管理员账号提权）；admin 不受这两条限制。
    关键参数：body 为 UserIn（用户名、姓名、角色、部门、联系方式、状态等）；
    用户名必须唯一，重复返回 400；角色 id 必须存在；未传密码时默认密码为 123456。
    返回值：新建用户的 UserOut。
    """
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    role = db.get(Role, body.role_id)
    if not role:
        raise HTTPException(status_code=400, detail="角色不存在")
    dept_id = body.dept_id
    if me.role.code != "admin":
        if role.code != "sales":
            raise HTTPException(status_code=403, detail="部门经理只能创建销售专员账号")
        dept_id = me.dept_id  # 经理建的账号一律归属本部门，忽略前端传的部门
    u = User(
        username=body.username,
        password_hash=hash_password(body.password or "123456"),
        real_name=body.real_name, role_id=role.id, dept_id=dept_id,
        phone=body.phone, email=body.email, status=body.status,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return user_out(u)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """查看单个用户详情。

    HTTP 方法与路径：GET /api/users/{user_id}。
    权限要求：admin 任意用户；manager 仅本部门成员，跨部门与不存在同样返回 404，
    避免经理通过状态码探测其他部门有哪些账号。
    返回值：该用户的 UserOut。
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    if me.role.code != "admin" and u.dept_id != me.dept_id:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user_out(u)


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserIn, db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """修改用户资料（姓名、角色、部门、联系方式、状态）。

    HTTP 方法与路径：PUT /api/users/{user_id}。
    权限要求：admin 任意用户；manager 只能改本部门的销售专员——不能改自己、
    不能改其他经理或管理员、不能把员工提升为非销售角色、也不能把人调到
    其他部门（否则等于绕过管理员做跨部门人事调动）。
    关键参数：body 为 UserIn；用户名不在可改字段之列；密码仅在 body.password
    非空时才重置（重新哈希并令旧令牌失效，审计#1），不传则保留原密码。
    自保校验（审计#26，与 delete_user 对称）：改角色/状态等价于变相
    删除，必须拦住两种事故——①把自己改到失去管理员权限或被禁用；
    ②让系统失去最后一个启用中的管理员。命中均返回 400。
    返回值：修改后的 UserOut；用户不存在返回 404。
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    role = db.get(Role, body.role_id)
    if not role:
        raise HTTPException(status_code=400, detail="角色不存在")
    dept_id = body.dept_id
    if me.role.code != "admin":
        if u.dept_id != me.dept_id:
            raise HTTPException(status_code=404, detail="用户不存在")
        if u.role and u.role.code != "sales":
            raise HTTPException(status_code=403, detail="部门经理只能修改销售专员账号")
        if role.code != "sales":
            raise HTTPException(status_code=403, detail="部门经理不能修改员工角色为经理或管理员")
        dept_id = me.dept_id  # 经理不能把员工调出本部门
    # 本次修改是否会让目标用户「失去启用中的管理员身份」（降权或禁用）（审计#26）
    was_active_admin = bool(u.role and u.role.code == "admin" and u.status == 1)
    loses_admin = was_active_admin and (role.code != "admin" or body.status != 1)
    if loses_admin and u.id == me.id:
        raise HTTPException(status_code=400, detail="不能修改自己的角色或状态使自己失去管理员权限/被禁用")
    if loses_admin:
        admin_role_ids = [r.id for r in db.query(Role).filter(Role.code == "admin").all()]
        others = (db.query(User)
                  .filter(User.role_id.in_(admin_role_ids), User.status == 1, User.id != u.id)
                  .count())
        if others == 0:
            raise HTTPException(status_code=400, detail="不能让系统失去最后一个启用中的管理员账号")
    u.real_name, u.role_id, u.dept_id = body.real_name, role.id, dept_id
    u.phone, u.email, u.status = body.phone, body.email, body.status
    if body.password:
        u.password_hash = hash_password(body.password)
        # 管理员重置密码同样让该用户旧令牌失效（审计#1 口径一致）
        u.token_version = (u.token_version or 0) + 1
    db.commit()
    db.refresh(u)
    return user_out(u)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), me: User = Depends(admin_or_manager)):
    """删除用户账号（带保护校验）。

    HTTP 方法与路径：DELETE /api/users/{user_id}。
    权限要求：admin 可删任意非自己的账号；manager 只能删本部门的销售专员，
    不能删自己、其他经理或管理员。
    删除前校验：不能删除自己的账号；不能删除最后一个管理员账号
    （否则系统将无人能进后台管理）；名下业务数据校验（审计#27，与
    删部门/删客户同一口径）：名下只要还有客户、商机或订单就拒绝删除
    并逐项列出数量——否则 owner_id 悬空，那批客户会从所有人列表里
    消失、无人认领；提示先转移负责人，或改用禁用账号代替删除。
    上述不满足均返回 400，用户不存在返回 404。
    返回值：{"msg": "已删除"}。
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    if me.role.code != "admin":
        if u.dept_id != me.dept_id:
            raise HTTPException(status_code=404, detail="用户不存在")
        if u.role and u.role.code != "sales":
            raise HTTPException(status_code=403, detail="部门经理只能删除销售专员账号")
    # 第一道保护：防止管理员误删自己、当场把自己锁在系统外
    if u.id == me.id:
        raise HTTPException(status_code=400, detail="不能删除自己的账号")
    if u.role and u.role.code == "admin":
        # 第二道保护：统计现存管理员数，只剩一个时禁止删除，避免后台无人可管
        admin_role_ids = [r.id for r in db.query(Role).filter(Role.code == "admin").all()]
        admin_count = db.query(User).filter(User.role_id.in_(admin_role_ids)).count()
        if admin_count <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一个管理员账号")
    # 第三道保护（审计#27）：名下业务数据未清零不许删，逐项列数
    refs = []
    n_customers = db.query(Customer).filter(Customer.owner_id == user_id).count()
    n_opps = db.query(Opportunity).filter(Opportunity.owner_id == user_id).count()
    n_orders = db.query(Order).filter(Order.owner_id == user_id).count()
    if n_customers:
        refs.append(f"{n_customers} 个客户")
    if n_opps:
        refs.append(f"{n_opps} 个商机")
    if n_orders:
        refs.append(f"{n_orders} 笔订单")
    if refs:
        raise HTTPException(status_code=400,
                            detail=f"用户「{u.username}」名下仍有{'、'.join(refs)}，请先转移负责人，或改用禁用账号代替删除")
    db.delete(u)
    db.commit()
    return {"msg": "已删除"}


# ---- 部门 ----
@router.get("/depts", response_model=list[DeptOut])
def list_depts(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """查询全部部门列表。

    HTTP 方法与路径：GET /api/depts。
    权限要求：仅 admin。
    返回值：DeptOut 列表。
    """
    return db.query(Dept).all()


@router.post("/depts", response_model=DeptOut)
def create_dept(body: DeptIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """新建部门。

    HTTP 方法与路径：POST /api/depts。
    权限要求：仅 admin。
    关键参数：body 为 DeptIn（名称、负责人、上级部门），字段直接展开建模。
    返回值：新建部门的 DeptOut。
    """
    d = Dept(**body.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


@router.get("/depts/{dept_id}", response_model=DeptOut)
def get_dept(dept_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """查看单个部门详情。

    HTTP 方法与路径：GET /api/depts/{dept_id}。
    权限要求：仅 admin。
    返回值：该部门的 DeptOut；部门不存在返回 404。
    """
    d = db.get(Dept, dept_id)
    if not d:
        raise HTTPException(status_code=404, detail="部门不存在")
    return d


@router.put("/depts/{dept_id}", response_model=DeptOut)
def update_dept(dept_id: int, body: DeptIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """修改部门的名称、负责人与上级部门。

    HTTP 方法与路径：PUT /api/depts/{dept_id}。
    权限要求：仅 admin。
    返回值：修改后的 DeptOut；部门不存在返回 404。
    """
    d = db.get(Dept, dept_id)
    if not d:
        raise HTTPException(status_code=404, detail="部门不存在")
    d.name, d.manager_id, d.parent_id = body.name, body.manager_id, body.parent_id
    db.commit()
    db.refresh(d)
    return d


@router.delete("/depts/{dept_id}")
def delete_dept(dept_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """删除部门（带关联引用校验）。

    HTTP 方法与路径：DELETE /api/depts/{dept_id}。
    权限要求：仅 admin。
    删除前校验：部门下只要还有用户、客户或下级部门中任一类引用，
    就拒绝删除并返回 400，detail 会逐项列出各有多少个，要求先转移或删除；
    这是为了避免删部门后留下 dept_id 悬空的业务数据。部门不存在返回 404。
    返回值：{"msg": "已删除"}。
    """
    d = db.get(Dept, dept_id)
    if not d:
        raise HTTPException(status_code=404, detail="部门不存在")
    # 三类引用逐项计数，命中的拼进报错文案，让管理员一次看清要先清理什么
    refs = []
    n_users = db.query(User).filter(User.dept_id == dept_id).count()
    n_customers = db.query(Customer).filter(Customer.dept_id == dept_id).count()
    n_children = db.query(Dept).filter(Dept.parent_id == dept_id).count()
    if n_users:
        refs.append(f"{n_users} 个用户")
    if n_customers:
        refs.append(f"{n_customers} 个客户")
    if n_children:
        refs.append(f"{n_children} 个下级部门")
    if refs:
        raise HTTPException(status_code=400,
                            detail=f"部门「{d.name}」下仍有{'、'.join(refs)}，请先转移或删除后再删除部门")
    db.delete(d)
    db.commit()
    return {"msg": "已删除"}
