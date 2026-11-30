// 文件职责：Pinia 认证状态仓库，集中管理登录 token 与当前用户信息，并与 localStorage 同步持久化。
// 说明：刷新页面后从 localStorage 恢复登录态；提供登录、拉取当前用户、退出登录三个动作，以及是否登录/是否管理员/角色中文名等计算属性。
import { defineStore } from 'pinia'
import { authApi } from '../api'

// 角色代码到中文名的映射：admin 超级管理员、manager 部门经理、sales 销售专员
export const ROLE_NAMES = {
  admin: '超级管理员',
  manager: '部门经理',
  sales: '销售专员'
}

// 认证仓库定义（id 为 'auth'）
export const useAuthStore = defineStore('auth', {
  // 状态：token 与 user 初始化时从 localStorage 恢复（无则为空字符串/null）
  state: () => ({
    token: localStorage.getItem('crm_token') || '',
    user: JSON.parse(localStorage.getItem('crm_user') || 'null')
  }),
  // 计算属性：是否已登录、是否为管理员、当前角色中文名
  getters: {
    isLoggedIn: (s) => !!s.token,
    isAdmin: (s) => s.user?.role_code === 'admin',
    roleName: (s) => ROLE_NAMES[s.user?.role_code] || s.user?.role_code || ''
  },
  actions: {
    // 登录：调用登录接口，保存返回的 access_token 与 user 到状态和 localStorage，返回 user
    async login(username, password) {
      const res = await authApi.login(username, password)
      this.token = res.access_token
      this.user = res.user
      localStorage.setItem('crm_token', res.access_token)
      localStorage.setItem('crm_user', JSON.stringify(res.user))
      return res.user
    },
    // 拉取当前用户信息：调用 /auth/me 刷新 user 并同步到 localStorage，返回 user
    async fetchMe() {
      this.user = await authApi.me()
      localStorage.setItem('crm_user', JSON.stringify(this.user))
      return this.user
    },
    // 退出登录：清空状态中的 token/user，并移除 localStorage 中的对应记录
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('crm_token')
      localStorage.removeItem('crm_user')
    }
  }
})
