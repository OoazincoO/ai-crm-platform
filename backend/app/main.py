"""应用入口模块：创建 FastAPI 应用、挂载全部业务路由，并负责启动初始化。

本文件是后端的启动点（uvicorn 指向 app.main:app）：它把 routers 子包里
的九个业务路由统一注册到应用上，并在启动事件中完成自动建表与种子数据
写入，保证首次运行零配置即可用。
"""
from fastapi import FastAPI

from .database import Base, SessionLocal, engine, ensure_added_columns
from .routers import admin, ai, auth, customers, opportunities, orders, products, reminders, stats
from .seed import seed

# FastAPI 应用实例：title/version 会显示在自动生成的接口文档（/docs）页上
app = FastAPI(title="客户赋能平台 CRM + AI 智能体", version="1.0.0")

# 统一挂载九个业务路由模块：登录鉴权、管理后台、客户、商机、产品、订单、
# 统计、AI 智能体、到期提醒；每个模块自带路径前缀，这里只做汇总注册
for r in (auth, admin, customers, opportunities, products, orders, stats, ai, reminders):
    app.include_router(r.router)


@app.on_event("startup")
def on_startup():
    """应用启动钩子：先按 ORM 模型自动建表，再写入种子演示数据。

    create_all 只创建尚不存在的表，不会改动已有表结构；
    seed 内部会判断用户表是否为空，非空时直接跳过，所以重复启动是安全的。
    这里单独开一个会话而不走 get_db 依赖，是因为启动阶段还没有请求上下文。
    """
    Base.metadata.create_all(bind=engine)
    ensure_added_columns()  # 给旧库补上后加的列（token_version / lose_reason），新库无操作
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


@app.get("/")
def root():
    """根路径：返回服务名称与文档地址，方便快速确认打开的是本服务。

    Returns:
        dict: 含服务名、接口文档路径和状态的简单信息。
    """
    return {"name": "客户赋能平台后端", "docs": "/docs", "status": "ok"}


@app.get("/health")
def health():
    """健康检查接口：无任何业务逻辑，只回 ok，供部署探活/人工巡检使用。

    Returns:
        dict: 固定返回 {"status": "ok"}。
    """
    return {"status": "ok"}
