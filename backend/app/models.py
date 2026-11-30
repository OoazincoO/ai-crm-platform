"""ORM 数据模型模块：定义系统全部数据库表结构。

本文件用 SQLAlchemy 声明式语法定义了三类实体：
- 系统类：Role（角色）、Dept（部门）、User（用户），支撑登录与权限；
- CRM 业务类：Customer（客户）、FollowLog（跟进记录）、Opportunity
  （商机）、Product（产品）、Order（订单）、Payment（回款）；
- AI 类：AIRecord（AI 调用记录），留存每次 AI 功能的输入输出便于追溯。
main.py 启动时按这些定义自动建表；security.py 的数据可见范围过滤也
依赖这里的 owner_id / dept_id 字段。
"""
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .database import Base


def now():
    """返回当前本地时间，作为各模型时间字段的统一默认值函数。

    之所以传函数本身（default=now）而不是调用结果，是为了让每条记录
    在插入时才取当下时间，而不是在模块加载时就固定成一个时刻。

    Returns:
        datetime: 当前本地时间。
    """
    return datetime.now()


class Role(Base):
    """角色表（sys_role）：系统权限的最小划分单位。

    预置三种角色：admin（超级管理员）、manager（部门经理）、sales
    （销售专员），由 seed.py 在首次启动时写入。用户通过 role_id 归属
    到一个角色，security.py 按角色 code 决定接口权限与数据可见范围。
    """
    __tablename__ = "sys_role"
    id = Column(Integer, primary_key=True)  # 主键
    name = Column(String(50), nullable=False)  # 角色中文名，如「部门经理」
    code = Column(String(50), unique=True, nullable=False)  # admin / manager / sales
    # 权限点列表（JSON 数组），如 ["customer", "order", "ai"]，admin 为 ["*"] 表示全部
    permissions_json = Column(JSON, default=list)


class Dept(Base):
    """部门表（sys_dept）：组织架构节点，用户归属到部门。

    manager 角色的数据可见范围就是「本部门」，靠用户和业务数据上的
    dept_id 与本表对应；parent_id 自引用形成部门树（上级部门）。
    """
    __tablename__ = "sys_dept"
    id = Column(Integer, primary_key=True)  # 主键
    name = Column(String(100), nullable=False)  # 部门名称，如「销售一部」
    manager_id = Column(Integer, ForeignKey("sys_user.id"), nullable=True)  # 部门负责人（用户 id），可为空
    parent_id = Column(Integer, ForeignKey("sys_dept.id"), nullable=True)  # 上级部门 id，自引用；顶级部门为空


class User(Base):
    """用户表（sys_user）：系统登录账号，一人一条记录。

    密码只存哈希值（见 security.hash_password），不存明文；
    status 为 1 表示启用，非 1 会被 get_current_user 拒绝登录。
    """
    __tablename__ = "sys_user"
    id = Column(Integer, primary_key=True)  # 主键
    username = Column(String(50), unique=True, nullable=False, index=True)  # 登录名，全局唯一并建索引加速登录查询
    password_hash = Column(String(255), nullable=False)  # 密码哈希串（pbkdf2$盐$哈希），绝不存明文密码
    real_name = Column(String(50), nullable=False)  # 真实姓名，用于页面展示
    role_id = Column(Integer, ForeignKey("sys_role.id"), nullable=False)  # 所属角色 → sys_role.id
    dept_id = Column(Integer, ForeignKey("sys_dept.id"), nullable=True)  # 所属部门 → sys_dept.id，可为空
    phone = Column(String(30))  # 联系电话（选填）
    email = Column(String(100))  # 邮箱（选填）
    status = Column(Integer, default=1)  # 状态：1=启用，其他值=禁用（无法登录）
    # 令牌版本号（审计#1）：签发 JWT 时写入载荷 ver，改密时 +1，
    # get_current_user 校验不一致即 401，实现「改密后旧令牌立即失效」
    token_version = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)  # 账号创建时间
    role = relationship("Role")  # 关联对象：该用户的角色，可直接 user.role.code 取角色编码
    dept = relationship("Dept", foreign_keys=[dept_id])  # 关联对象：该用户所属部门；Dept 里还有 manager_id 也指向用户表，需显式指定用 dept_id 这条外键


class Customer(Base):
    """客户表（crm_customer）：CRM 的核心业务实体，一条记录是一个客户。

    owner_id 指客户的负责人（销售），dept_id 指客户归属部门，两者是
    security.scope_filter 做三级数据可见范围过滤的依据；删除客户时
    其跟进记录会通过级联一并删除。
    """
    __tablename__ = "crm_customer"
    id = Column(Integer, primary_key=True)  # 主键
    name = Column(String(100), nullable=False)  # 客户联系人姓名，如「张总」
    company = Column(String(150))  # 客户所在公司名称
    phone = Column(String(30))  # 联系电话
    email = Column(String(100))  # 邮箱
    industry = Column(String(50))  # 所属行业，如零售/互联网/制造业
    level = Column(String(20), default="普通")  # 重要/普通/潜在
    source = Column(String(50))  # 客户来源，如展会/转介绍/官网/广告投放
    tags_json = Column(JSON, default=list)  # 标签列表（JSON 数组），如 ["老客户"]、["价格敏感"]
    owner_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False)  # 负责人 → sys_user.id，sales 只能看自己负责的客户
    dept_id = Column(Integer, ForeignKey("sys_dept.id"), nullable=True)  # 归属部门 → sys_dept.id，manager 按此看本部门客户
    status = Column(Integer, default=1)  # 状态：1=正常，其他值表示停用
    created_at = Column(DateTime, default=now)  # 客户录入时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最后更新时间，每次更新记录时自动刷新
    # 关联对象：该客户的全部跟进记录；cascade 表示删除客户时跟进记录一并删，避免孤儿数据
    follows = relationship("FollowLog", back_populates="customer", cascade="all, delete-orphan")


class FollowLog(Base):
    """跟进记录表（crm_follow_log）：销售对客户的一次跟进一条记录。

    next_time 是「下次跟进时间」，reminders 路由的到期提醒就靠它筛出
    已到期未跟进的客户；follow_time 记本次实际跟进时间。
    """
    __tablename__ = "crm_follow_log"
    id = Column(Integer, primary_key=True)  # 主键
    customer_id = Column(Integer, ForeignKey("crm_customer.id"), nullable=False)  # 被跟进的客户 → crm_customer.id
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False)  # 执行跟进的用户 → sys_user.id
    content = Column(Text, nullable=False)  # 跟进内容（长文本），如拜访结论、客户反馈
    follow_time = Column(DateTime, default=now)  # 本次跟进发生时间
    next_time = Column(DateTime, nullable=True)  # 约定的下次跟进时间，为空表示未约定；到期提醒按此字段判断
    created_at = Column(DateTime, default=now)  # 记录创建时间
    customer = relationship("Customer", back_populates="follows")  # 关联对象：本条记录所属的客户，与 Customer.follows 互为双向关联


class Opportunity(Base):
    """商机表（crm_opportunity）：一笔潜在交易从接触到成交的推进记录。

    stage 表示销售阶段，probability 是主观估计的成交概率（百分比整数）；
    amount 为预计金额，expected_close_date 为预计成交日期，到期提醒
    会关注临近预计成交日仍未成交的商机。
    """
    __tablename__ = "crm_opportunity"
    id = Column(Integer, primary_key=True)  # 主键
    customer_id = Column(Integer, ForeignKey("crm_customer.id"), nullable=False)  # 商机所属客户 → crm_customer.id
    owner_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False)  # 商机负责人 → sys_user.id
    dept_id = Column(Integer, ForeignKey("sys_dept.id"), nullable=True)  # 归属部门 → sys_dept.id
    title = Column(String(150), nullable=False)  # 商机标题，如「AI外呼采购」
    stage = Column(String(20), default="初次接触")
    # stage: 初次接触/需求确认/方案报价/合同签订/成交/流失
    amount = Column(Float, default=0)  # 预计成交金额（元）
    probability = Column(Integer, default=10)  # 成交概率（整数百分比，如 50 表示 50%），新建商机默认 10
    lose_reason = Column(String(255), nullable=True)  # 流失原因（审计#10）：仅阶段为「流失」时填写，其余为空；旧库由 ensure_added_columns 补列
    expected_close_date = Column(DateTime, nullable=True)  # 预计成交日期，可为空
    status = Column(Integer, default=1)  # 状态：1=正常，其他值表示停用
    created_at = Column(DateTime, default=now)  # 商机创建时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最后更新时间，推进阶段时自动刷新


class Product(Base):
    """产品表（crm_product）：可售卖的产品/服务目录，订单从这里选品。

    price 是目录价，订单金额按 price × quantity 计算（见 seed.py 与
    orders 路由）；status 非 1 时视为下架，不再出现在可选产品里。
    """
    __tablename__ = "crm_product"
    id = Column(Integer, primary_key=True)  # 主键
    name = Column(String(150), nullable=False)  # 产品名称，如「企业版CRM年费」
    category = Column(String(50))  # 产品分类，如软件服务/AI服务/实施服务
    price = Column(Float, default=0)  # 目录单价（元）
    description = Column(Text)  # 产品说明（长文本）
    status = Column(Integer, default=1)  # 状态：1=在售，其他值=下架


class Order(Base):
    """订单表（crm_order）：客户购买产品后生成的正式交易单。

    order_no 是对外的订单编号（唯一）；amount 为订单总金额；一笔订单
    可以有多条回款记录（分期回款），实际已回款金额由回款表聚合得出，
    不直接存在本表。删除订单时其回款记录会级联删除。
    """
    __tablename__ = "crm_order"
    id = Column(Integer, primary_key=True)  # 主键
    order_no = Column(String(40), unique=True, nullable=False)  # 订单编号，全局唯一，如 ORD20260001
    customer_id = Column(Integer, ForeignKey("crm_customer.id"), nullable=False)  # 下单客户 → crm_customer.id
    product_id = Column(Integer, ForeignKey("crm_product.id"), nullable=False)  # 购买的产品 → crm_product.id
    owner_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False)  # 订单负责人 → sys_user.id
    dept_id = Column(Integer, ForeignKey("sys_dept.id"), nullable=True)  # 归属部门 → sys_dept.id
    quantity = Column(Integer, default=1)  # 购买数量
    amount = Column(Float, default=0)  # 订单总金额（元），一般为产品单价 × 数量
    status = Column(String(20), default="待付款")  # 待付款/已付款/已完成/已取消
    created_at = Column(DateTime, default=now)  # 订单创建时间
    # 关联对象：该订单的全部回款记录；cascade 表示删除订单时回款一并删
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")


class Payment(Base):
    """回款表（crm_payment）：订单的一笔实际收款一条记录。

    订单支持分多次回款，所以回款独立成表；统计某订单已回款多少时，
    把本表中该订单的 amount 求和即可（schemas.OrderOut 的 paid_amount
    就是这样聚合出来的）。
    """
    __tablename__ = "crm_payment"
    id = Column(Integer, primary_key=True)  # 主键
    order_id = Column(Integer, ForeignKey("crm_order.id"), nullable=False)  # 所属订单 → crm_order.id
    amount = Column(Float, nullable=False)  # 本次回款金额（元）
    pay_time = Column(DateTime, default=now)  # 实际收款时间
    method = Column(String(30), default="银行转账")  # 收款方式，如银行转账
    remark = Column(String(255))  # 备注（选填）
    order = relationship("Order", back_populates="payments")  # 关联对象：本笔回款所属的订单，与 Order.payments 互为双向关联


class AIRecord(Base):
    """AI 调用记录表（ai_record）：每次调用 AI 功能留一条痕迹。

    保存调用人、针对的客户、AI 功能类型以及输入参数和输出文本，
    用于事后查看 AI 生成过什么内容、做使用统计；customer_id 可为空，
    因为个别 AI 功能（如周报）不针对具体客户。
    """
    __tablename__ = "ai_record"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False)  # 发起调用的用户 → sys_user.id
    customer_id = Column(Integer, ForeignKey("crm_customer.id"), nullable=True)  # 针对的客户 → crm_customer.id，可为空
    ai_type = Column(String(30), nullable=False)  # profile/script/potential/weekly-report/recommend
    input_json = Column(JSON)  # 本次调用的输入参数（JSON），便于复现当时的请求
    output_text = Column(Text)  # AI 返回的文本结果（长文本）
    created_at = Column(DateTime, default=now)  # 调用时间
