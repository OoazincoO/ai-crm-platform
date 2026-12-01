"""认证路由模块：负责登录发令牌、查看当前用户、修改密码三组接口。

在系统中的位置：所有业务接口都依赖 security.get_current_user 解析本模块
登录时签发的 JWT，因此本模块是前端进入系统的入口，前缀为 /api/auth。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import LoginIn, PasswordIn, UserOut
from ..security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["认证"])
logger = logging.getLogger("crm.auth")


def client_ip(request: Request) -> str:
    """取调用方 IP 用于日志：优先取反向代理写入的 X-Real-IP，退回直连地址。

    Nginx 转发后 request.client 拿到的是容器内网地址，真实来源在
    X-Real-IP 头里（见 frontend/nginx.conf），所以先看头再看 client。
    取不到时返回 "-"，保证日志字段永远有值。
    """
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "-")


def user_out(u: User) -> UserOut:
    """把 User 模型转成对外输出结构，并补上角色编码。

    UserOut 本身没有 role_code 字段与角色对象的对应关系，所以先用
    model_validate 做基础字段转换，再从 u.role 关联对象上取 code 填入，
    供前端按 admin/manager/sales 判断菜单与权限；无角色时填 None。
    """
    out = UserOut.model_validate(u)
    out.role_code = u.role.code if u.role else None
    return out


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    """用户登录。

    HTTP 方法与路径：POST /api/auth/login（无需登录即可访问）。
    权限要求：匿名可调用；账号 status 必须为 1（启用），否则返回 403。
    关键参数：body.username 用户名、body.password 明文密码（仅用于校验）。
    返回值：access_token（JWT）、token_type=bearer 及当前用户信息。
    安全留痕：登录失败与账号禁用都会写 warning 日志（含用户名与来源 IP），
    便于事后追查暴力破解；日志只记用户名，绝不记录密码或令牌。
    """
    user = db.query(User).filter(User.username == body.username).first()
    # 用户不存在和密码错误统一报同一句话，避免攻击者据此试探哪些用户名存在
    if not user or not verify_password(body.password, user.password_hash):
        logger.warning("登录失败：username=%s ip=%s 原因=账号不存在或密码错误",
                       body.username, client_ip(request))
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if user.status != 1:
        logger.warning("登录被拒：username=%s ip=%s 原因=账号已禁用", body.username, client_ip(request))
        raise HTTPException(status_code=403, detail="账号已禁用")
    logger.info("登录成功：username=%s role=%s ip=%s",
                user.username, user.role.code if user.role else "", client_ip(request))
    return {"access_token": create_token(user), "token_type": "bearer", "user": user_out(user)}


@router.post("/refresh")
def refresh(user: User = Depends(get_current_user)):
    """滑动续期（审计#2）：凭仍有效的令牌换发一枚新令牌。

    HTTP 方法与路径：POST /api/auth/refresh。
    权限要求：任意已登录角色（令牌必须未过期、未被改密作废）。
    前端在业务请求成功后节流调用本接口滚动续期，长挂页面不再被
    固定 12 小时有效期一刀切踢下线；令牌一旦过期仍须重新登录。
    返回值：与登录相同结构（access_token、token_type、user）。
    """
    return {"access_token": create_token(user), "token_type": "bearer", "user": user_out(user)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    """获取当前登录用户的信息。

    HTTP 方法与路径：GET /api/auth/me。
    权限要求：任意已登录且未被禁用的角色（admin/manager/sales 均可）。
    返回值：当前用户的 UserOut（含 role_code）。
    """
    return user_out(user)


@router.put("/password")
def change_password(body: PasswordIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """修改当前登录用户自己的密码。

    HTTP 方法与路径：PUT /api/auth/password。
    权限要求：任意已登录角色，且只能改自己的密码（对象来自令牌，不接受指定用户）。
    关键参数：body.old_password 原密码、body.new_password 新密码。
    返回值：{"msg": "密码已修改"}；原密码不对返回 400。
    """
    # 先验原密码再改，防止令牌被他人拿到后直接篡改密码把账号锁死
    if not verify_password(body.old_password, user.password_hash):
        logger.warning("改密失败：username=%s ip=%s 原因=原密码错误", user.username, client_ip(request))
        raise HTTPException(status_code=400, detail="原密码错误")
    # 只存哈希，不存明文
    user.password_hash = hash_password(body.new_password)
    # 令牌版本 +1（审计#1）：改密前签发的全部旧令牌立即失效，必须重新登录
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    logger.info("改密成功：username=%s ip=%s", user.username, client_ip(request))
    return {"msg": "密码已修改"}
