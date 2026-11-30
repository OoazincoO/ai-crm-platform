"""日志配置模块：统一日志格式、级别与输出目标。

在系统中的位置：main.py 在创建应用实例前调用 setup_logging()，之后各模块
只要 logging.getLogger(__name__) 就能拿到已配置好的日志器。默认输出到
标准输出（容器里由 docker logs 收集），设置 LOG_FILE 后同时写入滚动文件。

可配置的环境变量：
- LOG_LEVEL：日志级别，默认 INFO（调试时可设 DEBUG）
- LOG_FILE：日志文件绝对路径；不设置则只输出到控制台
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

# 模块级标记，保证重复调用 setup_logging 不会把 handler 挂两遍
_configured = False


def setup_logging() -> None:
    """初始化根日志器：控制台 handler + 可选的文件 handler。

    根日志器是全局唯一的，配好之后所有子日志器（如 crm.auth、crm.request）
    都会沿继承链使用同一套格式与输出目标，避免各模块各配一套。
    """
    global _configured
    if _configured:
        return

    level = os.getenv("LOG_LEVEL", "INFO").upper()
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(level)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    # 文件输出为可选：单文件 5MB 滚动，保留 3 个历史文件，避免长期运行撑满磁盘
    log_file = os.getenv("LOG_FILE")
    if log_file:
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    # uvicorn 自带的访问日志与本应用的请求日志重复，统一降到 WARNING，
    # 正常请求只留我们中间件那一条（带耗时），异常仍会照常打出来
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    _configured = True
