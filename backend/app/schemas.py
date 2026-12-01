"""接口数据结构模块：定义全部 API 的请求体与响应体（Pydantic 模型）。

命名约定：以 In 结尾的是请求体（前端传给后端），以 Out 结尾的是响应体
（后端返回给前端）。Out 模型都开启 from_attributes，可直接从
models.py 的 ORM 对象转换输出，并借此控制返回字段——例如 UserOut
刻意不含 password_hash，保证密码哈希永不出现在任何响应里。
"""
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field

# 校验约定：所有请求体（*In）都用 Field 声明边界，挡住超长字符串、负数金额、
# 非法概率等脏数据；不合规的请求由 FastAPI 在进业务代码前直接返回 422，
# 路由层不必重复判断。响应体（*Out）不加约束，避免历史数据被回读时报错。


class LoginIn(BaseModel):
    """登录请求体：POST /api/auth/login 的入参。"""
    username: str = Field(min_length=1, max_length=50)  # 登录名
    password: str = Field(min_length=1, max_length=128)  # 明文密码（仅在请求传输中出现，后端校验哈希后不保存）


class PasswordIn(BaseModel):
    """修改密码请求体：当前用户改密接口的入参，需先校验旧密码。"""
    old_password: str = Field(min_length=1, max_length=128)  # 旧密码，后端先用它验明身份再允许改密
    # 新密码限制 6–128 位：下限挡住空口令，上限避免超长串拖慢 PBKDF2 派生
    new_password: str = Field(min_length=6, max_length=128)  # 新密码，后端哈希后存入 password_hash


class UserIn(BaseModel):
    """用户新增/编辑请求体：管理后台维护用户账号接口的入参。

    新增时 password 必填；编辑时 password 留空表示不改密码，所以设为可选。
    """
    # 用户名限 3–50 位且只允许字母数字与 _ . -，避免出现空格、斜杠等导致
    # 前端路由或日志解析出问题；密码下限 6 位与改密接口保持一致
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")  # 登录名
    password: Optional[str] = Field(None, min_length=6, max_length=128)  # 密码：新增时传明文，编辑时为空表示不修改
    real_name: str = Field(min_length=1, max_length=50)  # 真实姓名
    role_id: int = Field(ge=1)  # 角色 id（见 models.Role）
    dept_id: Optional[int] = Field(None, ge=1)  # 部门 id，可为空
    phone: Optional[str] = Field(None, max_length=30)  # 联系电话（选填）
    email: Optional[str] = Field(None, max_length=100)  # 邮箱（选填）
    status: int = Field(1, ge=0, le=1)  # 状态：1=启用，其他值=禁用


class UserOut(BaseModel):
    """用户响应体：返回给前端的用户信息。

    刻意不包含 password_hash 字段，避免密码哈希泄露到前端；
    role_code 是后端额外补出的角色编码（如 admin），方便前端按角色控制界面。
    """
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.User）转换
    id: int  # 用户 id
    username: str  # 登录名
    real_name: str  # 真实姓名
    role_id: int  # 角色 id
    role_code: Optional[str] = None  # 角色编码 admin/manager/sales，非 ORM 字段，由后端组装时补上
    dept_id: Optional[int] = None  # 部门 id
    phone: Optional[str] = None  # 联系电话
    email: Optional[str] = None  # 邮箱
    status: int  # 状态：1=启用，其他值=禁用
    created_at: Optional[datetime] = None  # 账号创建时间


class DeptIn(BaseModel):
    """部门新增/编辑请求体：管理后台维护部门接口的入参。"""
    name: str  # 部门名称
    manager_id: Optional[int] = None  # 部门负责人（用户 id），可为空
    parent_id: Optional[int] = None  # 上级部门 id，顶级部门为空


class DeptOut(DeptIn):
    """部门响应体：在 DeptIn 字段基础上补上数据库生成的 id。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Dept）转换
    id: int  # 部门 id


class RoleOut(BaseModel):
    """角色响应体：角色列表接口返回，用于前端展示与分配角色时的下拉选项。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Role）转换
    id: int  # 角色 id
    name: str  # 角色中文名
    code: str  # 角色编码 admin/manager/sales
    permissions_json: Optional[Any] = None  # 权限点列表（JSON 数组），类型不固定故用 Any


class CustomerIn(BaseModel):
    """客户新增/编辑请求体：客户管理接口的入参。

    注意前端传的是 tags（标签列表），与 ORM 字段名 tags_json 不同，
    路由层负责把 tags 写进 tags_json；owner_id 为空时后端默认设为当前用户。
    """
    # 手机号允许空串（前端未填时可能提交 ""）或 5–20 位的数字、加号、
    # 连字符、空格与括号，兼容 13800000000 / +86-10-88886666 等常见写法
    name: str = Field(min_length=1, max_length=50)  # 客户联系人姓名
    company: Optional[str] = Field(None, max_length=100)  # 公司名称
    phone: Optional[str] = Field(None, pattern=r"^$|^[0-9+\-\s()]{5,20}$")  # 联系电话
    email: Optional[str] = Field(None, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")  # 邮箱
    industry: Optional[str] = Field(None, max_length=50)  # 所属行业
    level: str = "普通"  # 客户等级：重要/普通/潜在，默认「普通」
    source: Optional[str] = Field(None, max_length=50)  # 客户来源
    tags: List[str] = Field(default_factory=list, max_length=20)  # 标签列表，对应 ORM 的 tags_json 字段
    owner_id: Optional[int] = Field(None, ge=1)  # 负责人 id，为空时由后端默认设为当前登录用户


class CustomerOut(BaseModel):
    """客户响应体：客户列表与详情接口返回，与 models.Customer 字段一一对应。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Customer）转换
    id: int  # 客户 id
    name: str  # 客户联系人姓名
    company: Optional[str] = None  # 公司名称
    phone: Optional[str] = None  # 联系电话
    email: Optional[str] = None  # 邮箱
    industry: Optional[str] = None  # 所属行业
    level: Optional[str] = None  # 客户等级：重要/普通/潜在
    source: Optional[str] = None  # 客户来源
    tags_json: Optional[Any] = None  # 标签列表（JSON 数组），类型不固定故用 Any
    owner_id: int  # 负责人 id
    dept_id: Optional[int] = None  # 归属部门 id
    status: int  # 状态：1=正常，其他值表示停用
    created_at: Optional[datetime] = None  # 录入时间
    updated_at: Optional[datetime] = None  # 最后更新时间


class FollowIn(BaseModel):
    """新增跟进记录请求体：在客户详情里添加一条跟进时提交。"""
    content: str = Field(min_length=1, max_length=1000)  # 跟进内容，不允许空白提交
    next_time: Optional[datetime] = None  # 约定的下次跟进时间，为空表示未约定


class FollowOut(BaseModel):
    """跟进记录响应体：客户跟进历史列表接口返回。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.FollowLog）转换
    id: int  # 记录 id
    customer_id: int  # 所属客户 id
    user_id: int  # 执行跟进的用户 id
    content: str  # 跟进内容
    follow_time: Optional[datetime] = None  # 本次跟进时间
    next_time: Optional[datetime] = None  # 下次跟进时间
    created_at: Optional[datetime] = None  # 记录创建时间


class OpportunityIn(BaseModel):
    """商机新增/编辑请求体：商机管理接口的入参。

    owner_id 为空时由后端默认设为当前登录用户（见 OpportunityOut 中
    owner_id 为必填，是后端组装后的结果）。
    """
    customer_id: int = Field(ge=1)  # 商机所属客户 id
    title: str = Field(min_length=1, max_length=100)  # 商机标题
    stage: str = "初次接触"  # 销售阶段：初次接触/需求确认/方案报价/合同签订/成交/流失
    amount: float = Field(0, ge=0)  # 预计成交金额（元），不允许负数
    probability: int = Field(10, ge=0, le=100)  # 成交概率（整数百分比），默认 10
    lose_reason: Optional[str] = Field(None, max_length=200)  # 流失原因（审计#10），仅阶段为「流失」时有意义
    expected_close_date: Optional[datetime] = None  # 预计成交日期
    owner_id: Optional[int] = Field(None, ge=1)  # 负责人 id，为空时由后端默认设为当前登录用户


class OpportunityOut(OpportunityIn):
    """商机响应体：继承 OpportunityIn 的字段，再补 id、归属与状态等后端字段。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Opportunity）转换
    id: int  # 商机 id
    owner_id: int  # 负责人 id（覆盖父类的可选定义，响应中必有值）
    dept_id: Optional[int] = None  # 归属部门 id
    status: int  # 状态：1=正常，其他值表示停用
    created_at: Optional[datetime] = None  # 创建时间


class StageIn(BaseModel):
    """推进商机阶段请求体：只改阶段（及可选的概率），不走整体编辑接口。"""
    stage: str  # 目标阶段
    probability: Optional[int] = Field(None, ge=0, le=100)  # 同时调整成交概率时才传，不传则保持原值
    lose_reason: Optional[str] = Field(None, max_length=200)  # 流失原因（审计#10）：推进到「流失」时可一并提交


class ProductIn(BaseModel):
    """产品新增/编辑请求体：产品管理接口的入参。"""
    name: str = Field(min_length=1, max_length=100)  # 产品名称
    category: Optional[str] = Field(None, max_length=50)  # 产品分类
    price: float = Field(0, ge=0)  # 目录单价（元），不允许负数
    description: Optional[str] = Field(None, max_length=500)  # 产品说明
    status: int = Field(1, ge=0, le=1)  # 状态：1=在售，其他值=下架


class ProductOut(ProductIn):
    """产品响应体：在 ProductIn 字段基础上补上数据库生成的 id。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Product）转换
    id: int  # 产品 id


class OrderIn(BaseModel):
    """新建订单请求体：下单时只需指定客户、产品与数量。

    订单编号、总金额、初始状态都由后端生成/计算，不接受前端传入，
    防止前端篡改金额；owner_id 为空时默认当前登录用户。
    """
    customer_id: int = Field(ge=1)  # 下单客户 id
    product_id: int = Field(ge=1)  # 购买的产品 id
    quantity: int = Field(1, ge=1, le=9999)  # 购买数量，至少 1 件且不接受离谱大数（审计#13 下限口径一致）
    owner_id: Optional[int] = Field(None, ge=1)  # 负责人 id，为空时由后端默认设为当前登录用户


class OrderOut(BaseModel):
    """订单响应体：订单列表与详情接口返回，含后端聚合出的已回款金额。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Order）转换
    id: int  # 订单 id
    order_no: str  # 订单编号（后端生成，全局唯一）
    customer_id: int  # 下单客户 id
    product_id: int  # 产品 id
    owner_id: int  # 负责人 id
    dept_id: Optional[int] = None  # 归属部门 id
    quantity: int  # 购买数量
    amount: float  # 订单总金额（元）
    paid_amount: float = 0  # 后端聚合回款表得出，避免前端逐单查回款
    unpaid_amount: float = 0  # 未回款额 = amount - paid_amount（审计#12），后端一并算出供列表展示与部分回款标识
    status: str  # 订单状态：待付款/已付款/已完成/已取消
    created_at: Optional[datetime] = None  # 下单时间


class OrderStatusIn(BaseModel):
    """变更订单状态请求体：订单状态流转接口的入参，只传目标状态。"""
    status: str  # 目标状态：待付款/已付款/已完成/已取消之一


class PaymentIn(BaseModel):
    """新增回款请求体：给某笔订单登记一笔收款时提交。"""
    amount: float = Field(gt=0)  # 本次回款金额（元），必须为正数（审计#11 口径一致）
    method: str = Field("银行转账", max_length=30)  # 收款方式，默认银行转账
    remark: Optional[str] = Field(None, max_length=200)  # 备注（选填）


class PaymentOut(PaymentIn):
    """回款响应体：继承 PaymentIn 的字段，再补 id、所属订单与收款时间。"""
    model_config = ConfigDict(from_attributes=True)  # 允许直接从 ORM 对象（models.Payment）转换
    id: int  # 回款记录 id
    order_id: int  # 所属订单 id
    pay_time: Optional[datetime] = None  # 实际收款时间


# ---- AI ----
# 以下五个模型是 AI 智能体接口（routers/ai.py）的请求体；
# AI 接口直接返回生成的文本结果，没有单独定义 Out 模型。
class AIProfileIn(BaseModel):
    """AI 客户画像请求体：指定要生成画像的客户。"""
    customer_id: int  # 目标客户 id


class AIScriptIn(BaseModel):
    """AI 话术生成请求体：按场景与客户需求生成跟进话术。

    customer_id 可为空（不针对具体客户的通用话术）；scene 是话术场景，
    demand 是客户需求描述，两者共同决定生成内容。
    """
    customer_id: Optional[int] = Field(None, ge=1)  # 目标客户 id，为空表示生成通用话术
    scene: str = Field("首次跟进", max_length=50)  # 话术场景，默认「首次跟进」
    demand: str = Field("", max_length=500)  # 客户需求描述，可为空；限长避免超出模型上下文


class AIPotentialIn(BaseModel):
    """AI 潜力评估请求体：指定要评估成交潜力的客户。"""
    customer_id: int  # 目标客户 id


class AIWeeklyIn(BaseModel):
    """AI 周报生成请求体：为指定用户（默认本人）汇总一周工作生成周报。"""
    user_id: Optional[int] = None  # manager/admin 可指定看某人，默认本人


class AIRecommendIn(BaseModel):
    """AI 产品推荐请求体：为指定客户推荐产品，可控制返回条数。"""
    customer_id: int = Field(ge=1)  # 目标客户 id
    top_n: int = Field(3, ge=1, le=10)  # 推荐产品数量上限，默认 3 个
