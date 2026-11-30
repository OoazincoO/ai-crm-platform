"""全局配置模块：集中读取环境变量，给数据库连接与 JWT 鉴权提供参数。

本文件是后端最底层的配置来源：database.py 用这里的 DATABASE_URL 建
数据库引擎，security.py 用这里的 JWT_SECRET / JWT_EXPIRE_MINUTES
签发和校验登录令牌。所有配置都可通过环境变量覆盖，代码里的值只是
本地开发用的默认值。
"""
import os

# 开发默认 SQLite 零配置；生产/课堂 MySQL8 时设置环境变量，例如:
# DATABASE_URL=mysql+pymysql://user:pass@localhost:3306/crm_ai?charset=utf8mb4
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./crm.db")
# JWT 签名密钥：默认值仅供本地开发，正式部署必须用环境变量换成随机强密钥，
# 否则任何人都能伪造令牌
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
# JWT 令牌有效期（分钟），默认 720 分钟（12 小时），避免用户频繁重新登录
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
