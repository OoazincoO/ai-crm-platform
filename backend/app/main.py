"""应用入口模块：创建 FastAPI 应用、挂载全部业务路由，并负责启动初始化。

本文件是后端的启动点（uvicorn 指向 app.main:app）：它把 routers 子包里
的九个业务路由统一注册到应用上，并在启动事件中完成自动建表与种子数据
写入，保证首次运行零配置即可用。
"""
import logging
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .database import Base, SessionLocal, engine, ensure_added_columns
from .logging_config import setup_logging
from .routers import admin, ai, auth, customers, opportunities, orders, products, reminders, stats
from .seed import seed

# 日志必须在创建应用之前配置，之后各模块的 getLogger 才能继承到同一套格式
setup_logging()
logger = logging.getLogger("crm.request")

# FastAPI 应用实例：title/version 会显示在自动生成的接口文档（/docs）页上
app = FastAPI(title="客户赋能平台 CRM + AI 智能体", version="1.0.0")

# 统一挂载九个业务路由模块：登录鉴权、管理后台、客户、商机、产品、订单、
# 统计、AI 智能体、到期提醒；每个模块自带路径前缀，这里只做汇总注册
for r in (auth, admin, customers, opportunities, products, orders, stats, ai, reminders):
    app.include_router(r.router)


@app.middleware("http")
async def log_request(request: Request, call_next):
    """请求日志中间件：记录每次调用的方法、路径、状态码与耗时。

    HTTP 中间件是唯一能同时拿到「请求」与「响应」的统一入口，放在这里
    就不用每个路由各写一遍日志。耗时用 perf_counter 计算（单调时钟，
    不受系统时间调整影响）。分级策略：5xx 记 error、4xx 记 warning、
    其余记 info，让运维看日志时能一眼分出严重程度。
    注意不打印请求体与查询串，避免把密码等敏感参数写进日志。
    """
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        # call_next 抛出说明异常逃逸到了最外层，这里先记录再原样抛出，
        # 交给下面的全局异常处理器生成统一的 500 响应
        logger.exception("未捕获异常 %s %s", request.method, request.url.path)
        raise
    cost_ms = (time.perf_counter() - started) * 1000
    if response.status_code >= 500:
        logger.error("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, cost_ms)
    elif response.status_code >= 400:
        logger.warning("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, cost_ms)
    else:
        logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, cost_ms)
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    """兜底异常处理器：把未预料的异常记成 error（含完整堆栈）再返回 500。

    业务层主动抛的 HTTPException 由 FastAPI 自己处理，不会走到这里；
    能进来的都是代码缺陷或依赖故障（如数据库连接断开），必须留痕才查得动。
    对外只回一句笼统提示，不把堆栈或 SQL 细节暴露给调用方。
    """
    logger.exception("请求处理失败 %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误，请稍后重试"})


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
    # 只记录驱动与库名，不打印含账号密码的完整连接串
    logging.getLogger("crm.app").info(
        "应用启动完成：数据库=%s，库=%s", engine.url.drivername, engine.url.database)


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
