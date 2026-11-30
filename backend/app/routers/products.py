"""商品路由模块：负责商品（产品/服务）主数据的增删改查。

在系统中的位置：商品是订单定价的来源（下单时按商品单价算金额），
前缀 /api/products。商品属于全公司共享主数据、不按部门/负责人隔离，
所以读接口对所有已登录角色开放，写接口只允许 admin 与 manager。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, Product, User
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
    """删除商品（带订单引用校验，审计#16）。

    HTTP 方法与路径：DELETE /api/products/{pid}。
    权限要求：仅 admin、manager。
    删除前校验：订单只存 product_id，商品被删后历史订单会显示成
    「#id」无名氏——只要有订单引用过该商品就拒绝删除（400），并提示
    改用「下架」（status=0）保留历史可读性。
    返回值：{"msg": "已删除"}；商品不存在返回 404。
    """
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail="商品不存在")
    n_orders = db.query(Order).filter(Order.product_id == pid).count()
    if n_orders:
        raise HTTPException(status_code=400,
                            detail=f"商品「{p.name}」已被 {n_orders} 笔订单引用，不能删除；如不再售卖请改为下架")
    db.delete(p)
    db.commit()
    return {"msg": "已删除"}
