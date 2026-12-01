// 文件职责：封装全局唯一的 Axios 实例 http，统一处理接口基础路径、超时、JWT 携带与错误提示。
// 说明：请求拦截器自动在请求头带上本地存储的 token；响应拦截器集中处理 401 未授权（清登录态并跳登录页）及其余业务错误（弹出后端 detail 提示）。
import axios from 'axios'
import { ElMessage } from 'element-plus'

// baseURL 用相对 /api：开发时由 vite 代理到 localhost:8000，生产由部署层转发
// 创建 Axios 实例：baseURL 为相对路径 /api，请求超时 30 秒
const http = axios.create({
  baseURL: '/api',
  timeout: 30000
})

// 请求拦截器：自动带 JWT
// 逻辑：从 localStorage 读取 crm_token，若存在则写入 Authorization: Bearer <token> 请求头
http.interceptors.request.use((config) => {
  const token = localStorage.getItem('crm_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 滑动续期（审计#2）：业务请求成功后，若距上次续期已超过 5 分钟，
// 静默调一次 /auth/refresh 换新令牌并写回 localStorage，让长挂页面
// 不被固定有效期一刀切踢下线；续期失败不打扰用户（原令牌可能仍有效）。
let lastRefreshAt = 0
function maybeRefresh(response) {
  const url = response.config?.url || ''
  if (url.includes('/auth/') || !localStorage.getItem('crm_token')) return
  const now = Date.now()
  if (now - lastRefreshAt < 5 * 60 * 1000) return
  lastRefreshAt = now
  http.post('/auth/refresh').then((r) => {
    if (r.data?.access_token) localStorage.setItem('crm_token', r.data.access_token)
  }).catch(() => {})
}

// 响应拦截器：401 跳登录，其余错误统一提示后端 detail
// 成功时先尝试滑动续期（审计#2）再透传 response；失败时按状态码分支：
// - 401：清除本地 token 与用户信息，若当前不在登录页则提示登录失效并跳转 /login；
// - 其他状态：优先弹出后端返回的 detail 字符串，否则弹出 axios 的 error.message 或「请求失败」。
// 最后统一 Promise.reject(error)，让调用方仍能感知失败。
http.interceptors.response.use(
  (response) => {
    maybeRefresh(response)
    return response
  },
  (error) => {
    const status = error.response?.status
    const detail = error.response?.data?.detail
    if (status === 401) {
      localStorage.removeItem('crm_token')
      localStorage.removeItem('crm_user')
      if (window.location.pathname !== '/login') {
        ElMessage.error('登录已失效，请重新登录')
        window.location.href = '/login'
      } else {
        // 在登录页收到的 401 就是账号或密码不对，必须给用户明确反馈，
        // 否则点完登录只是转一下，看起来像按钮坏了
        ElMessage.error(typeof detail === 'string' && detail ? detail : '用户名或密码错误')
      }
    } else {
      ElMessage.error(typeof detail === 'string' ? detail : (error.message || '请求失败'))
    }
    return Promise.reject(error)
  }
)

// 默认导出该 Axios 实例，供 src/api/index.js 中各业务 API 模块使用
export default http
