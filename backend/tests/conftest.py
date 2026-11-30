"""测试全局配置与共享 fixture（pytest 自动加载，无需在用例里导入）。

隔离方式（整个测试会话共用一套环境，scope="session"）：
- 数据库：导入 app 之前就把 DATABASE_URL 改指到临时目录下的 SQLite
  文件，与开发库完全分开，测试数据互不污染、用完随临时目录丢弃。
- 大模型：主动移除 LLM_API_KEY，保证 AI 接口默认走 rule-mock 规则
  模拟、结果可断言；需要测 llm 通道的用例自行用 monkeypatch 打桩。
- 账号：用应用种子数据里的三个演示账号（admin/manager/sales）真实
  登录换取令牌，各角色的请求头做成 fixture 供用例直接声明使用。
"""
import os
import sys
import tempfile

# 必须在导入 app 之前把 DATABASE_URL 指向临时库、并确保无 LLM Key（AI 走规则模拟）
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test_crm.db")
os.environ.pop("LLM_API_KEY", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    """全局 TestClient：整个会话共用一个，进入上下文时触发应用 startup
    （自动建表并写入种子数据），之后所有用例都在这套种子数据上运行。"""
    with TestClient(app) as c:  # 进入上下文触发 startup 建表+种子
        yield c


def _login(client, username, password):
    """内部小工具（非 fixture）：用种子账号真实调登录接口，返回带 Bearer
    令牌的请求头字典；登录失败直接断言报错，避免用例拿到假令牌继续跑。"""
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_h(client):
    """管理员（admin）登录请求头：用于用户/部门管理等仅管理员可测的接口。"""
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="session")
def manager_h(client):
    """经理（manager）登录请求头：可见范围为本部门全部客户。"""
    return _login(client, "manager", "manager123")


@pytest.fixture(scope="session")
def sales_h(client):
    """销售（sales）登录请求头：大多数业务用例的主视角，可见范围仅本人名下客户。"""
    return _login(client, "sales", "sales123")


@pytest.fixture(scope="session")
def sales_customer_id(client, sales_h):
    """销售名下第一个客户的 ID：商机/订单/AI 等需要挂靠客户的用例共用，
    免得每个用例重复查列表取 ID。"""
    r = client.get("/api/customers", headers=sales_h)
    return r.json()["items"][0]["id"]
