<!-- 主布局组件：登录后的整体框架——左侧深色导航菜单、顶部标题栏（含当前用户、修改密码、退出登录）、右侧内容区路由出口，并内置修改密码弹窗 -->
<template>
  <el-container class="layout">
    <!-- 左侧边栏：平台标题 + 导航菜单（菜单项与路由一一对应，「用户与部门」仅管理员可见）；可折叠（审计#28） -->
    <el-aside :width="collapsed ? '64px' : '220px'" class="aside">
      <div class="logo">{{ collapsed ? 'CRM' : '客户赋能平台' }}</div>
      <el-menu :default-active="$route.path" router :collapse="collapsed" class="menu" background-color="#001529"
        text-color="#c0c8d2" active-text-color="#ffffff">
        <el-menu-item index="/dashboard"><el-icon><DataBoard /></el-icon><span>数据看板</span></el-menu-item>
        <el-menu-item index="/customers"><el-icon><User /></el-icon><span>客户管理</span></el-menu-item>
        <el-menu-item index="/opportunities"><el-icon><TrendCharts /></el-icon><span>商机管理</span></el-menu-item>
        <el-menu-item index="/products"><el-icon><Goods /></el-icon><span>商品管理</span></el-menu-item>
        <el-menu-item index="/orders"><el-icon><List /></el-icon><span>订单管理</span></el-menu-item>
        <el-menu-item index="/ai"><el-icon><MagicStick /></el-icon><span>AI 工作台</span></el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/admin"><el-icon><Setting /></el-icon><span>用户与部门</span></el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <!-- 顶部栏：侧栏折叠按钮（审计#28）、当前页面标题、当前登录用户信息与角色标签、修改密码/退出登录入口 -->
      <el-header class="header">
        <el-button link class="collapse-btn" @click="collapsed = !collapsed">
          <el-icon :size="20"><Fold v-if="!collapsed" /><Expand v-else /></el-icon>
        </el-button>
        <span class="header-title">{{ $route.meta.title || '' }}</span>
        <span class="spacer" />
        <span class="user-info">
          {{ auth.user?.real_name }}（{{ auth.user?.username }}）
          <el-tag size="small" type="primary">{{ auth.roleName }}</el-tag>
        </span>
        <el-button link type="primary" @click="showPwd = true">修改密码</el-button>
        <el-button link type="danger" @click="onLogout">退出登录</el-button>
      </el-header>
      <!-- 内容区：渲染当前路由对应的业务页面 -->
      <el-main>
        <router-view />
      </el-main>
    </el-container>

    <!-- 修改密码弹窗：填写原密码与新密码后提交 -->
    <el-dialog v-model="showPwd" title="修改密码" width="420px">
      <el-form :model="pwdForm" label-width="90px">
        <el-form-item label="原密码"><el-input v-model="pwdForm.old_password" type="password" show-password /></el-form-item>
        <el-form-item label="新密码"><el-input v-model="pwdForm.new_password" type="password" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showPwd = false">取消</el-button>
        <el-button type="primary" @click="onChangePwd">确定</el-button>
      </template>
    </el-dialog>
  </el-container>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../store/auth'
import { authApi } from '../api'

// 认证状态仓库：提供当前用户、角色名、是否管理员、退出登录等
const auth = useAuthStore()
// 路由实例：用于退出/改密后跳转
const router = useRouter()
// 侧边栏是否折叠（审计#28）：小屏（<768px）默认折叠，顶栏汉堡按钮可手动切换
const collapsed = ref(false)
onMounted(() => {
  if (window.innerWidth < 768) collapsed.value = true
})
// 是否显示修改密码弹窗
const showPwd = ref(false)
// 修改密码表单：old_password 原密码、new_password 新密码
const pwdForm = reactive({ old_password: '', new_password: '' })

// 退出登录：清除本地登录态并跳转到登录页
function onLogout() {
  auth.logout()
  router.push('/login')
}

// 提交修改密码：调用接口成功后提示并强制重新登录（复用 onLogout）
async function onChangePwd() {
  await authApi.changePassword(pwdForm.old_password, pwdForm.new_password)
  ElMessage.success('密码已修改，请重新登录')
  showPwd.value = false
  onLogout()
}
</script>

<style scoped>
/* 布局样式：整体占满视口高度；侧边栏深色背景；顶栏白色底带下边框 */
.layout { height: 100vh; }
.aside { background: #001529; display: flex; flex-direction: column; }
.logo {
  color: #fff; font-size: 17px; font-weight: 600;
  padding: 18px 20px; border-bottom: 1px solid rgba(255,255,255,.12);
}
.menu { border-right: none; flex: 1; }
.header {
  background: #fff; display: flex; align-items: center; gap: 14px;
  border-bottom: 1px solid #e4e7ed;
}
.header-title { font-size: 16px; font-weight: 600; }
.header .spacer { flex: 1; }
.user-info { color: #606266; font-size: 14px; display: flex; gap: 8px; align-items: center; }
.collapse-btn { padding: 0; }
.aside { transition: width .2s; overflow: hidden; }
.menu:not(.el-menu--collapse) { width: 220px; }
/* 小屏适配（审计#28）：顶栏收紧、用户信息只保留角色标签、主内容区减小内边距 */
@media (max-width: 768px) {
  .header { gap: 8px; padding: 0 10px; }
  .user-info { display: none; }
  :deep(.el-main) { padding: 10px; }
}
</style>
