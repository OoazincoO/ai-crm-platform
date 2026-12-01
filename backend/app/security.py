"""安全与权限模块：密码哈希、JWT 令牌、当前用户解析与数据可见范围。

本文件是全后端的鉴权中枢，各路由都依赖它：
- 登录时用 verify_password 校验密码、用 create_token 签发令牌；
- 受保护接口用 get_current_user 解析令牌得到当前用户，
  用 require_roles 限制可访问的角色；
- 列表查询用 scope_filter / can_access 按角色收窄数据可见范围，
  实现 admin 看全部、manager 看本部门、sales 只看自己负责的数据。
"""
import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import JWT_EXPIRE_MINUTES, JWT_SECRET
from .database import get_db
from .models import User

# 安全相关事件（登录失败、令牌无效、越权）统一走这个日志器，
# 日志里只记用户名/角色/路径，不记令牌原文与密码
logger = logging.getLogger("crm.security")

# OAuth2 密码模式的令牌获取地址：告诉 FastAPI（及 /docs 文档页）令牌要
# 从登录接口拿；请求进来时它只负责从 Authorization: Bearer 头里取出令牌字符串
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# ---- 密码哈希（标准库 pbkdf2，避免额外依赖）----
def hash_password(password: str) -> str:
    """把明文密码哈希成可入库的字符串。

    每个密码单独生成 16 字节随机盐，再用 PBKDF2-HMAC-SHA256 迭代
    120000 次派生密钥：加盐保证相同密码的哈希也不同（防彩虹表），
    高迭代次数则抬高暴力破解成本。只用标准库实现，不引入额外依赖。

    Args:
        password: 用户设置的明文密码。

    Returns:
        str: 形如 "pbkdf2$盐的十六进制$派生密钥的十六进制" 的串，
        校验时按 $ 拆开即可还原盐值重算比对。
    """
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验明文密码与入库哈希是否匹配（登录时调用）。

    从 stored 中拆出当初的盐，用同样的算法和迭代次数重新派生，
    再与存量哈希比对。比对用 hmac.compare_digest 做恒定时间比较，
    避免普通字符串比较因提前退出而泄露时序信息。

    Args:
        password: 用户本次输入的明文密码。
        stored: 数据库中保存的哈希串（hash_password 的输出格式）。

    Returns:
        bool: 匹配返回 True；不匹配或 stored 格式异常一律返回 False，
        让登录失败走统一提示，不暴露具体出错环节。
    """
    try:
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 120_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


# ---- JWT ----
def create_token(user: User) -> str:
    """为登录成功的用户签发 JWT 令牌。

    载荷只放识别身份所需的最小信息：sub（用户 id，JWT 规范的主体字段）、
    用户名与角色编码，以及 exp 过期时间；用 JWT_SECRET 做 HS256 签名，
    服务端无状态保存，校验时重新验签即可。

    Args:
        user: 刚通过密码校验的用户对象。

    Returns:
        str: 签名后的 JWT 字符串，前端后续请求放在 Bearer 头里带回。
    """
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role.code if user.role else "",
        # 令牌版本（审计#1）：与用户表 token_version 对照，改密后旧令牌版本落后即失效
        "ver": user.token_version or 0,
        "exp": datetime.utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """FastAPI 依赖：把请求中的 JWT 解析成当前登录用户。

    流程：oauth2_scheme 先从请求头取出令牌 → 用密钥验签并解码
    （过期、篡改、格式错误都会抛异常）→ 按载荷里的 sub 查用户 →
    再确认账号存在且处于启用状态（status == 1）。任一步失败都抛
    401，让前端统一跳回登录页。几乎所有受保护接口都依赖它。

    Args:
        token: 由 oauth2_scheme 从 Authorization 头注入的令牌字符串。
        db: 由 get_db 注入的数据库会话。

    Returns:
        User: 当前登录用户的 ORM 对象。

    Raises:
        HTTPException: 401，令牌无效/过期，或账号不存在/已禁用。
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except Exception:
        # 过期、签名不符、载荷结构异常都落到这里；不打印 token 本身，避免日志泄露凭据
        logger.warning("令牌校验失败，按未登录处理")
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    if not user or user.status != 1:
        logger.warning("令牌有效但账号不可用：sub=%s", payload.get("sub"))
        raise HTTPException(status_code=401, detail="账号不存在或已禁用")
    # 令牌版本校验（审计#1）：改密会让用户表 token_version +1，
    # 此前签发的令牌载荷 ver 落后于库中版本 → 视为失效，要求重新登录
    if int(payload.get("ver") or 0) != (user.token_version or 0):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def require_roles(*codes):
    """FastAPI 依赖工厂：生成「只允许指定角色访问」的校验依赖。

    用法是 Depends(require_roles("admin")) 这类声明：返回的 checker
    先通过 get_current_user 拿到当前用户，再判断其角色编码是否在
    允许名单内，不在则抛 403。把角色判断收敛到这里，各路由不用
    重复写权限判断代码。

    Args:
        *codes: 允许访问的角色编码，如 "admin"、"manager"。

    Returns:
        callable: 可直接传给 Depends 的校验函数，通过时返回当前用户。
    """
    def checker(request: Request, user: User = Depends(get_current_user)):
        """校验当前用户角色是否在允许名单内，在则放行并返回该用户。

        被拒时写一条 warning 日志（谁、什么角色、访问了哪个路径），
        越权尝试属于安全事件，答辩演示时也能从日志里看到拦截过程。
        """
        if user.role.code not in codes:
            logger.warning("越权访问被拒：username=%s role=%s path=%s",
                           user.username, user.role.code, request.url.path)
            raise HTTPException(status_code=403, detail="无权限执行此操作")
        return user

    return checker


# ---- 数据可见范围 ----
def scope_filter(query, model, user: User):
    """admin 全部；manager 本部门 (dept_id)；sales 只看自己 (owner_id)。

    给列表类查询追加过滤条件用：调用方先建好基础查询，再把本函数
    返回的查询拿去执行，从而保证三种角色看到的数据范围不同。
    前提是 model 上带有 dept_id 与 owner_id 字段（客户、商机、订单
    都满足；无此字段的模型不要用本函数）。

    Args:
        query: 尚未执行的 SQLAlchemy 查询对象。
        model: 查询对应的 ORM 模型类，用来取 dept_id / owner_id 列。
        user: 当前登录用户，按其角色决定过滤方式。

    Returns:
        追加了范围过滤的查询对象；admin 直接原样返回（不加过滤）。
    """
    role = user.role.code
    if role == "admin":
        return query
    if role == "manager":
        return query.filter(model.dept_id == user.dept_id)
    return query.filter(model.owner_id == user.id)


def can_access(user: User, owner_id, dept_id) -> bool:
    """判断当前用户是否有权访问某一条具体记录（详情/编辑/删除前调用）。

    与 scope_filter 是同一套三级规则的单条版本：admin 任意记录都可；
    manager 看 dept_id 是否等于其部门；sales 看 owner_id 是否是本人。

    Args:
        user: 当前登录用户。
        owner_id: 目标记录的负责人 id。
        dept_id: 目标记录的归属部门 id。

    Returns:
        bool: 有权访问返回 True，否则 False（调用方据此抛 403/404）。
    """
    role = user.role.code
    if role == "admin":
        return True
    if role == "manager":
        return dept_id == user.dept_id
    return owner_id == user.id
