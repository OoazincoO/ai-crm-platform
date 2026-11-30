// 文件职责：定义前端全部路由表并创建 Vue Router 实例，同时注册全局前置守卫做登录与权限校验。
// 说明：/login 为公开页；其余页面均嵌套在 MainLayout 布局下；admin 页额外要求管理员角色。
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../store/auth'

// 路由表：各业务页面组件均采用懒加载（动态 import）；meta.public 标记公开页，meta.title 为顶栏标题，meta.adminOnly 标记仅管理员可访问
const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('../layout/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { title: '数据看板' } },
      { path: 'customers', name: 'customers', component: () => import('../views/Customers.vue'), meta: { title: '客户管理' } },
      { path: 'customers/:id', name: 'customer-detail', component: () => import('../views/CustomerDetail.vue'), meta: { title: '客户详情' } },
      { path: 'opportunities', name: 'opportunities', component: () => import('../views/Opportunities.vue'), meta: { title: '商机管理' } },
      { path: 'products', name: 'products', component: () => import('../views/Products.vue'), meta: { title: '商品管理' } },
      { path: 'orders', name: 'orders', component: () => import('../views/Orders.vue'), meta: { title: '订单管理' } },
      { path: 'ai', name: 'ai', component: () => import('../views/AiWorkbench.vue'), meta: { title: 'AI 工作台' } },
      { path: 'admin', name: 'admin', component: () => import('../views/Admin.vue'), meta: { title: '用户与部门', staffOnly: true } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

// 创建路由实例：使用 HTML5 History 模式
const router = createRouter({
  history: createWebHistory(),
  routes
})

// 全局前置守卫：
// - 访问非公开页且未登录时，重定向到 /login 并带上 redirect 参数（登录后可跳回原目标页）；
// - 已登录时访问 /login，直接跳到数据看板；
// - 访问 staffOnly 页面（用户与部门管理）但既非管理员也非部门经理时，跳回数据看板；
// - 其余情况放行（返回 true）。
router.beforeEach((to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isLoggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.path === '/login' && auth.isLoggedIn) {
    return { path: '/dashboard' }
  }
  // 经理可进入员工管理页，但页面内只放行本部门销售专员（后端接口同样有校验）
  if (to.meta.staffOnly && !['admin', 'manager'].includes(auth.user?.role_code)) {
    return { path: '/dashboard' }
  }
  return true
})

// 默认导出路由实例，供 main.js 安装到应用上
export default router
