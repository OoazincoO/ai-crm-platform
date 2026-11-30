// 文件职责：各页面共用的下拉数据组合式函数、枚举常量与格式化工具函数的集合。
// 说明：useCustomerOptions / useProductOptions / useUserOptions 封装下拉数据的加载逻辑；
// CUSTOMER_LEVELS 等常量统一各页面的等级/阶段/状态/支付方式选项；fmtMoney / fmtRate / fmtTime 统一金额、比率、时间的展示格式。
import { ref } from 'vue'
import { customerApi, productApi, adminApi } from '../api'

// 各页面共用：客户下拉（远程搜索，审计#30）、商品下拉、可选用户下拉（仅 admin 接口可用时）
// 组合式函数：客户下拉改远程搜索——输入关键词按需调列表接口拉一页（20 条），
// 不再写死拉满 100 条导致第 101 个客户永远选不到。
// - searchCustomers(keyword)：远程搜索方法，供 el-select 的 remote-method 调用
// - loadCustomers()：兼容旧调用名，等价于 searchCustomers('') 拉第一页
// - ensureCustomer(id)：预填场景按 id 拉单个客户并入选项，保证下拉能回显已选客户（审计#3）
export function useCustomerOptions() {
  // 客户下拉选项列表
  const customers = ref([])
  // 远程搜索加载状态（供 el-select 的 loading 展示）
  const customerLoading = ref(false)
  // 按关键词远程搜索客户（空关键词拉第一页）
  async function searchCustomers(keyword = '') {
    customerLoading.value = true
    try {
      const res = await customerApi.list({ page: 1, size: 20, keyword: keyword || '' })
      customers.value = res.items || []
    } finally {
      customerLoading.value = false
    }
  }
  // 兼容旧调用名：首次加载拉第一页
  async function loadCustomers() {
    return searchCustomers('')
  }
  // 预填回显：选项里没有该客户时按 id 拉取并置顶并入
  async function ensureCustomer(id) {
    if (!id || customers.value.some((c) => c.id === id)) return
    try {
      const c = await customerApi.get(id)
      customers.value = [c, ...customers.value]
    } catch { /* 无权访问/不存在时静默忽略，下拉保持未选状态 */ }
  }
  return { customers, customerLoading, searchCustomers, loadCustomers, ensureCustomer }
}

// 组合式函数：提供商品下拉数据 products 与加载方法 loadProducts（拉取全部商品列表）
export function useProductOptions() {
  // 商品下拉选项列表
  const products = ref([])
  // 加载商品下拉数据
  async function loadProducts() {
    products.value = await productApi.list()
  }
  return { products, loadProducts }
}

// 组合式函数：提供用户下拉数据 users 与加载方法 loadUsers（调用管理员用户接口；无权限时静默置空）
export function useUserOptions() {
  // 用户下拉选项列表
  const users = ref([])
  // 加载用户下拉数据
  async function loadUsers() {
    try {
      users.value = await adminApi.users()
    } catch {
      users.value = [] // 非 admin 无此接口权限，下拉留空即可
    }
  }
  return { users, loadUsers }
}

// 组合式函数（审计#23）：提供本部门成员下拉数据 members 与加载方法 loadMembers
// 走 /api/dept-members（任意角色可调、范围按角色收窄），供周报选人等非 admin 场景使用
export function useDeptMemberOptions() {
  // 本部门成员下拉选项列表
  const members = ref([])
  // 加载本部门成员数据
  async function loadMembers() {
    try {
      members.value = await adminApi.deptMembers()
    } catch {
      members.value = []
    }
  }
  return { members, loadMembers }
}

// 客户等级枚举（由低到高）
export const CUSTOMER_LEVELS = ['普通', '重要', 'VIP']
// 商机阶段枚举（按推进顺序）
export const OPP_STAGES = ['初次接触', '需求确认', '方案报价', '合同签订', '成交', '流失']
// 订单状态枚举
export const ORDER_STATUSES = ['待付款', '已付款', '已完成', '已取消']
// 回款/支付方式枚举
export const PAY_METHODS = ['银行转账', '微信', '支付宝', '现金', '其他']

// 格式化金额：入参 v（空值按 0 处理），返回带 ¥ 前缀、千分位分隔、保留两位小数的字符串
export function fmtMoney(v) {
  return `¥${Number(v || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2 })}`
}
// 格式化比率：入参 v 为小数（如 0.256），返回百分比字符串（如 25.6%）
export function fmtRate(v) {
  return `${(Number(v || 0) * 100).toFixed(1)}%`
}
// 格式化时间：入参 v 为后端时间字符串，将 T 替换为空格并截取到分钟（YYYY-MM-DD HH:mm）；为空时返回 '-'
export function fmtTime(v) {
  return v ? String(v).replace('T', ' ').slice(0, 16) : '-'
}
