"""商品路由模块：负责商品（产品/服务）主数据的增删改查。

在系统中的位置：商品是订单定价的来源（下单时按商品单价算金额），
前缀 /api/products。商品属于全公司共享主数据、不按部门/负责人隔离，
所以读接口对所有已登录角色开放，写接口只允许 admin 与 manager。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Product, User
from ..schemas import ProductIn, ProductOut
from ..security import get_current_user, require_roles

router = APIRouter(prefix="/api/products", tags=["商品"])
# 写权限依赖单独抽出复用：新增/修改/删除共用同一组角色（admin、manager）
write_roles = require_roles("admin", "manager")


@router.get("", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """查询全部商品列表（不分页、不做数据范围过滤）。

    HTTP 方法与路径：GET /api/products。
    权限要求：任意已登录角色（admin/manager/sales 均可读）。
    返回值：ProductOut 列表。
    """
    return db.query(Product).all()


@router.post("", response_model=ProductOut)
def create_product(body: ProductIn, db: Session = Depends(get_db), _: User = Depends(write_roles)):
    """新建商品。

    HTTP 方法与路径：POST /api/products。
    权限要求：仅 admin、manager（sales 调用返回 403）。
    关键参数：body 为 ProductIn，字段直接展开建模。
    返回值：新建商品的 ProductOut。
    """
    p = Product(**body.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/{pid}", response_model=ProductOut)
def get_product(pid: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """查看单个商品详情。

    HTTP 方法与路径：GET /api/products/{pid}。
    权限要求：任意已登录角色。
    返回值：该商品的 ProductOut；商品不存在返回 404。
    """
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail="商品不存在")
    return p


@router.put("/{pid}", response_model=ProductOut)
def update_product(pid: int, body: ProductIn, db: Session = Depends(get_db), _: User = Depends(write_roles)):
    """修改商品（body 中的字段逐个覆盖）。

    HTTP 方法与路径：PUT /api/products/{pid}。
    权限要求：仅 admin、manager。
    返回值：修改后的 ProductOut；商品不存在返回 404。
    """
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail="商品不存在")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{pid}")
def delete_product(pid: int, db: Session = Depends(get_db), _: User = Depends(write_roles)):
    """删除商品。

    HTTP 方法与路径：DELETE /api/products/{pid}。
    权限要求：仅 admin、manager。
    返回值：{"msg": "已删除"}；商品不存在返回 404。
    注意：删除前没有检查该商品是否已被订单引用（以代码实际为准）。
    """
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail="商品不存在")
    db.delete(p)
    db.commit()
    return {"msg": "已删除"}
