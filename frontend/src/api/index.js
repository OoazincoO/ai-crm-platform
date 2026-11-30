// 文件职责：按业务域汇总全部后端接口的前端调用函数，是页面与后端 REST API 之间的统一入口。
// 说明：每个导出的对象对应一个业务模块（认证、统计、客户、提醒、商机、商品、订单、AI、管理），
// 方法内部基于 ./http 的 Axios 实例发请求，并通过 data() 工具统一只返回响应体 data。
import http from './http'

// 工具函数 data(p)：入参为 Axios 请求 Promise，返回只包含响应体 r.data 的 Promise，简化各接口的写法
const data = (p) => p.then((r) => r.data)

// 认证接口：登录、获取当前用户、修改密码
export const authApi = {
  // 登录：参数 username 用户名、password 密码；返回包含 access_token 与 user 的响应体
  login: (username, password) => data(http.post('/auth/login', { username, password })),
  // 获取当前登录用户信息；无参数，返回用户对象
  me: () => data(http.get('/auth/me')),
  // 滑动续期（审计#2）：凭有效令牌换新令牌（http 拦截器内部节流调用，页面一般不直接用）
  refresh: () => data(http.post('/auth/refresh')),
  // 修改密码：参数 old_password 原密码、new_password 新密码
  changePassword: (old_password, new_password) =>
    data(http.put('/auth/password', { old_password, new_password }))
}

// 统计接口：供数据看板 Dashboard 使用的各类聚合数据
export const statsApi = {
  // 个人业绩统计（客户数、订单数、销售额、转化率等）
  personal: () => data(http.get('/stats/personal')),
  // 部门业绩统计（部门总销售额与各成员业绩）
  department: () => data(http.get('/stats/department')),
  // 转化漏斗数据（客户总数、已建商机、已下单、成交商机等）
  conversion: () => data(http.get('/stats/conversion')),
  // 商机按阶段分布数据
  opportunityStage: () => data(http.get('/stats/opportunity-stage')),
  // 月度趋势：参数 months 为统计的近几个月，默认 6 个月
  monthlyTrend: (months = 6) => data(http.get('/stats/monthly-trend', { params: { months } }))
}

// 客户接口：客户增删改查、跟进记录、Excel 导入导出
export const customerApi = {
  // 分页查询客户列表：参数 params 含 keyword/tag/page/size 等查询条件
  list: (params) => data(http.get('/customers', { params })),
  // 聚合当前可见客户的全部标签（审计#7）：供列表页标签筛选下拉使用
  tags: () => data(http.get('/customers/tags')),
  // 按 id 查询单个客户详情
  get: (id) => data(http.get(`/customers/${id}`)),
  // 新建客户：参数 body 为客户字段对象
  create: (body) => data(http.post('/customers', body)),
  // 按 id 更新客户：参数 id、body
  update: (id, body) => data(http.put(`/customers/${id}`, body)),
  // 按 id 删除客户
  remove: (id) => data(http.delete(`/customers/${id}`)),
  // 查询某客户的全部跟进记录：参数 id 为客户 id
  follows: (id) => data(http.get(`/customers/${id}/follows`)),
  // 为某客户新增跟进记录：参数 id、body（含 content、next_time 等）
  addFollow: (id, body) => data(http.post(`/customers/${id}/follows`, body)),
  // 修改某客户的一条跟进记录（审计#4）：参数 id 客户 id、fid 跟进记录 id、body
  updateFollow: (id, fid, body) => data(http.put(`/customers/${id}/follows/${fid}`, body)),
  // 删除某客户的一条跟进记录（审计#4）：参数 id 客户 id、fid 跟进记录 id
  removeFollow: (id, fid) => data(http.delete(`/customers/${id}/follows/${fid}`)),
  // 导出客户 Excel：以 blob 形式返回文件内容，供页面触发浏览器下载
  exportExcel: () => http.get('/customers/export', { responseType: 'blob' }).then((r) => r.data),
  // 导入客户 Excel：参数 file 为文件对象，内部组装 FormData 后上传，返回导入统计结果
  importExcel: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return data(http.post('/customers/import', fd))
  }
}

// 提醒接口：待办提醒列表（跟进到期、商机成交、待付款订单等）
export const reminderApi = {
  // 查询当前用户的待办提醒列表
  list: () => data(http.get('/reminders'))
}

// 商机接口：商机增删改查与阶段推进
export const opportunityApi = {
  // 查询商机列表：参数 stage 为阶段筛选（为空字符串时不带筛选参数）
  list: (stage = '') => data(http.get('/opportunities', { params: stage ? { stage } : {} })),
  // 新建商机：参数 body 为商机字段对象
  create: (body) => data(http.post('/opportunities', body)),
  // 按 id 更新商机：参数 id、body
  update: (id, body) => data(http.put(`/opportunities/${id}`, body)),
  // 推进商机阶段：参数 id、stage 新阶段、probability 成交概率（可由后端自动调整）、lose_reason 流失原因（审计#10，推进到流失时传）
  updateStage: (id, stage, probability, lose_reason) =>
    data(http.put(`/opportunities/${id}/stage`, { stage, probability, lose_reason })),
  // 按 id 删除商机
  remove: (id) => data(http.delete(`/opportunities/${id}`))
}

// 商品接口：商品增删改查
export const productApi = {
  // 查询全部商品列表
  list: () => data(http.get('/products')),
  // 新建商品：参数 body 为商品字段对象
  create: (body) => data(http.post('/products', body)),
  // 按 id 更新商品：参数 id、body
  update: (id, body) => data(http.put(`/products/${id}`, body)),
  // 按 id 删除商品
  remove: (id) => data(http.delete(`/products/${id}`))
}

// 订单接口：订单查询/创建/状态变更/删除与回款记录
export const orderApi = {
  // 分页查询订单列表（审计#15）：参数 params 含 status/page/size
  list: (params = {}) => data(http.get('/orders', { params })),
  // 新建订单：参数 body 含 customer_id、product_id、quantity，金额由后端计算
  create: (body) => data(http.post('/orders', body)),
  // 删除订单（审计#15）：仅待付款且无回款的订单可删，后端校验
  remove: (id) => data(http.delete(`/orders/${id}`)),
  // 更新订单状态：参数 id、status 新状态
  updateStatus: (id, status) => data(http.put(`/orders/${id}/status`, { status })),
  // 查询某订单的回款记录列表：参数 id 为订单 id
  payments: (id) => data(http.get(`/orders/${id}/payments`)),
  // 为某订单新增回款记录：参数 id、body（含 amount、method、remark 等）
  addPayment: (id, body) => data(http.post(`/orders/${id}/payments`, body))
}

// AI 接口：客户画像、话术生成、潜力识别、周报生成、智能推荐（结果带 source 区分大模型/规则模拟）
// 超时单独放宽（审计#25）：真模型响应可能慢于普通接口，统一给 120 秒，避免被全局 30 秒先掐断误报失败
const AI_TIMEOUT = { timeout: 120000 }
export const aiApi = {
  // 生成客户画像：参数 customer_id 客户 id
  profile: (customer_id) => data(http.post('/ai/profile', { customer_id }, AI_TIMEOUT)),
  // 生成跟进话术与邮件模板：参数 body 含 customer_id、scene、demand 等
  script: (body) => data(http.post('/ai/script', body, AI_TIMEOUT)),
  // 识别客户潜力：参数 customer_id 客户 id
  potential: (customer_id) => data(http.post('/ai/potential', { customer_id }, AI_TIMEOUT)),
  // 生成周报：参数 user_id 可选，不传时后端按当前登录用户生成
  weeklyReport: (user_id) => data(http.post('/ai/weekly-report', user_id ? { user_id } : {}, AI_TIMEOUT)),
  // 智能推荐商品：参数 customer_id 客户 id、top_n 推荐数量（默认 3）
  recommend: (customer_id, top_n = 3) => data(http.post('/ai/recommend', { customer_id, top_n }, AI_TIMEOUT))
}

// 管理接口：角色查询，以及用户、部门的增删改查（主要供管理员页面使用）
export const adminApi = {
  // 查询全部角色列表（只读）
  roles: () => data(http.get('/roles')),
  // 本部门成员名单（审计#23）：任意角色可调，范围按角色收窄，供周报选人等场景使用
  deptMembers: () => data(http.get('/dept-members')),
  // 查询全部用户列表
  users: () => data(http.get('/users')),
  // 新建用户：参数 body 为用户字段对象
  createUser: (body) => data(http.post('/users', body)),
  // 按 id 更新用户：参数 id、body
  updateUser: (id, body) => data(http.put(`/users/${id}`, body)),
  // 按 id 删除用户
  removeUser: (id) => data(http.delete(`/users/${id}`)),
  // 查询全部部门列表
  depts: () => data(http.get('/depts')),
  // 新建部门：参数 body 为部门字段对象
  createDept: (body) => data(http.post('/depts', body)),
  // 按 id 更新部门：参数 id、body
  updateDept: (id, body) => data(http.put(`/depts/${id}`, body)),
  // 按 id 删除部门
  removeDept: (id) => data(http.delete(`/depts/${id}`))
}
