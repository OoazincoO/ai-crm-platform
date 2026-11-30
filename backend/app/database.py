"""数据库连接模块：创建 SQLAlchemy 引擎与会话工厂，并提供会话依赖。

本文件是全后端访问数据库的统一入口：models.py 的 ORM 模型都继承这里
的 Base；main.py 启动时用这里的 engine 建表；各路由通过 get_db 依赖
拿到数据库会话（Session）。
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATABASE_URL

# SQLite 是单文件数据库、默认不允许跨线程共用连接，FastAPI 又是多线程处理请求，
# 所以用 SQLite 时必须关掉 check_same_thread 检查；MySQL 等数据库不需要这个参数
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
# 数据库引擎：全局单例，内部维护连接池，整个进程共用一个即可
engine = create_engine(DATABASE_URL, connect_args=connect_args)
# 会话工厂：每次调用 SessionLocal() 得到一个新会话；
# autoflush=False / autocommit=False 表示不自动刷写、不自动提交，
# 事务的提交与回滚时机完全由业务代码显式控制
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
# ORM 声明基类：models.py 中所有模型类都继承它，SQLAlchemy 据此收集表结构，
# main.py 启动时用 Base.metadata.create_all 按这些定义自动建表
Base = declarative_base()


# 后加字段清单（审计#1/#10）：create_all 不会给已存在的表补列，
# 旧库升级靠启动时逐项检查补列；值是 ADD COLUMN 用的列定义
ADDED_COLUMNS = {
    "sys_user": {"token_version": "INTEGER DEFAULT 0"},
    "crm_opportunity": {"lose_reason": "VARCHAR(255)"},
}


def ensure_added_columns():
    """启动时轻量补列：检查 ADDED_COLUMNS 里登记的列是否存在，缺失才 ALTER。

    只做「加可空/带默认值的列」这类向后兼容变更；全新库由 create_all 按
    模型直接建好，本函数检查后无事可做。由 main.py 在 create_all 后调用。
    """
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, cols in ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def get_db():
    """FastAPI 依赖：为每个请求提供一个数据库会话，请求结束时自动关闭。

    以生成器方式写是为了让 FastAPI 在请求处理完后执行 finally 块，
    保证会话一定被关闭、连接归还连接池，不会泄漏。

    Yields:
        Session: 绑定到全局 engine 的 SQLAlchemy 会话对象。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
