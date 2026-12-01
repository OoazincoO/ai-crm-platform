<!-- 主布局组件：登录后的整体框架——左侧深色导航菜单、顶部标题栏（含当前用户、修改密码、退出登录）、右侧内容区路由出口，并内置修改密码弹窗 -->
<template>
  <el-container class="layout">
    <!-- 左侧边栏：平台标题 + 导航菜单（菜单项与路由一一对应，「用户与部门」仅管理员可见）；可折叠（审计#28），ref 供选中竖线定位 -->
    <el-aside ref="asideRef" :width="collapsed ? '64px' : '220px'" class="aside">
      <div class="logo">{{ collapsed ? 'CRM' : '客户赋能平台' }}</div>
      <el-menu :default-active="$route.path" router :collapse="collapsed" class="menu" background-color="#001529"
        text-color="#c0c8d2" active-text-color="#ffffff">
        <el-menu-item index="/dashboard"><el-icon><DataBoard /></el-icon><span>数据看板</span></el-menu-item>
        <el-menu-item index="/customers"><el-icon><User /></el-icon><span>客户管理</span></el-menu-item>
        <el-menu-item index="/opportunities"><el-icon><TrendCharts /></el-icon><span>商机管理</span></el-menu-item>
        <el-menu-item index="/products"><el-icon><Goods /></el-icon><span>商品管理</span></el-menu-item>
        <el-menu-item index="/orders"><el-icon><List /></el-icon><span>订单管理</span></el-menu-item>
        <el-menu-item index="/ai"><el-icon><MagicStick /></el-icon><span>AI 工作台</span></el-menu-item>
        <el-menu-item v-if="auth.isAdmin || auth.user?.role_code === 'manager'" index="/admin"><el-icon><Setting /></el-icon><span>用户与部门</span></el-menu-item>
      </el-menu>
      <!-- 选中竖线：独立的一整条元素。切页时线头先窜出去、线尾在半程开始加速跟上，
           最终收束成选中行的高度（上下填满） -->
      <div class="menu-indicator" :style="{
        top: indicator.top + 'px',
        height: indicator.height + 'px',
        opacity: indicator.visible ? 1 : 0
      }" />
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
      <el-main class="main">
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
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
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
// 当前路由：路径变化时驱动竖线移动到新位置
const route = useRoute()
// 侧边栏根节点：竖线的定位基准
const asideRef = ref(null)
// 是否显示修改密码弹窗
const showPwd = ref(false)

// 竖线状态：top 相对侧边栏顶部、height 当前高度、visible 控制首次定位前不显示
const indicator = reactive({ top: 0, height: 0, visible: false })

// 整段动画时长（毫秒）—— 要快要短，节奏压到 170ms
const MOVE_MS = 170

// 逐帧动画句柄
let rafId = 0

// 线头：起步快、末端缓，负责先窜出去
const easeOutCubic = t => 1 - Math.pow(1 - t, 3)
// 线尾：匀加速（t²），和线头同时起步但一开始走得很慢，靠加速度追上来
const easeInQuad = t => t * t

function stopAnim() {
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
}

// 量出当前选中项在侧边栏中的位置与高度
function measureTarget() {
  const el = asideRef.value?.$el || asideRef.value
  if (!el) return null
  const active = el.querySelector('.el-menu-item.is-active')
  if (!active) return null
  const itemRect = active.getBoundingClientRect()
  const asideRect = el.getBoundingClientRect()
  return { top: itemRect.top - asideRect.top, height: itemRect.height }
}

// 直接落位（首次进入、菜单项增减、窗口缩放时用，不做动画）
function place(target) {
  stopAnim()
  indicator.top = target.top
  indicator.height = target.height
  indicator.visible = true
}

// 延伸式移动：线头与线尾同一时刻起步，但走法不同 ——
// 线头 easeOut 一上来就快，线尾 easeIn 从零速匀加速，于是前半程被拉开、后半程追平，
// 长度先变长再收回目标行高。向下移动时线头是下边缘、线尾是上边缘；向上移动则相反。
function animateTo(target) {
  const prevTop = indicator.top
  const prevBottom = prevTop + indicator.height
  const nextBottom = target.top + target.height

  // 位置和高度都没变就不用动
  if (Math.abs(prevTop - target.top) < 1 && Math.abs(indicator.height - target.height) < 1) return

  const movingDown = target.top > prevTop
  const headFrom = movingDown ? prevBottom : prevTop
  const headTo = movingDown ? nextBottom : target.top
  const tailFrom = movingDown ? prevTop : prevBottom
  const tailTo = movingDown ? target.top : nextBottom

  stopAnim()
  const t0 = performance.now()

  function step(now) {
    const p = Math.min(1, (now - t0) / MOVE_MS)
    const head = headFrom + (headTo - headFrom) * easeOutCubic(p)
    const tail = tailFrom + (tailTo - tailFrom) * easeInQuad(p)
    indicator.top = Math.min(head, tail)
    indicator.height = Math.abs(head - tail)
    if (p < 1) {
      rafId = requestAnimationFrame(step)
    } else {
      rafId = 0
      indicator.top = target.top
      indicator.height = target.height
    }
  }
  rafId = requestAnimationFrame(step)
}

// 等 is-active 类切换、菜单项重排完成后再量，避免量到旧位置
function onRouteChange() {
  nextTick(() => requestAnimationFrame(() => {
    const target = measureTarget()
    if (target) animateTo(target)
  }))
}

// 重排类变化（角色切换、窗口缩放）：直接落位，不做延伸
function relocate() {
  nextTick(() => requestAnimationFrame(() => {
    const target = measureTarget()
    if (target) place(target)
    else indicator.visible = false
  }))
}

onMounted(() => {
  relocate()
  window.addEventListener('resize', relocate)
})

onBeforeUnmount(() => {
  stopAnim()
  window.removeEventListener('resize', relocate)
})

// 切页 → 竖线延伸过去；角色变化导致「用户与部门」出现/消失 → 直接重新落位
watch(() => route.path, onRouteChange)
watch(() => auth.user?.role_code, relocate)
// 折叠/展开侧栏后菜单几何变化 → 竖线直接重新落位
watch(collapsed, relocate)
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
/* 侧边栏作为竖线定位的基准容器 */
.aside { position: relative; background: #001529; display: flex; flex-direction: column; }
.logo {
  color: #fff; font-size: 15px; font-weight: 500; letter-spacing: .04em;
  padding: 20px; border-bottom: 1px solid rgba(255, 255, 255, .08);
}
.menu { border-right: none; flex: 1; }

/* 菜单项：底色与文字切换留出过渡 */
.menu :deep(.el-menu-item) {
  transition: background-color .18s ease, color .18s ease;
}

/* 选中项：深色底 + 白色文字 */
.menu :deep(.el-menu-item.is-active) {
  background: #0b2a4a !important;
  color: #fff !important;
  font-weight: 500;
}

/* 选中项图标跟随高亮 */
.menu :deep(.el-menu-item.is-active .el-icon) {
  color: #409eff;
}

/* 悬停：比选中状态浅一档的深色；已选中项再悬停时微微提亮 */
.menu :deep(.el-menu-item:hover) {
  background: rgba(255, 255, 255, .06) !important;
}

.menu :deep(.el-menu-item.is-active:hover) {
  background: #0d3054 !important;
}

/* 白色竖线：一整条独立元素，top/height 由 JS 逐帧写入（线头线尾各走各的缓动），
   所以这里不能再给 top/height 加 CSS 过渡，否则两套动画会互相打架；
   只保留透明度过渡用于首次淡入 */
.menu-indicator {
  position: absolute;
  left: 0;
  width: 2px;
  background: #fff;
  border-radius: 0 1px 1px 0;
  pointer-events: none;
  z-index: 2;
  will-change: top, height;
  transition: opacity .12s ease;
}
.header {
  background: var(--surface); display: flex; align-items: center; gap: 12px;
  height: 52px; padding: 0 20px; border-bottom: 1px solid var(--line-1);
}
.header-title { font-size: 14px; font-weight: 500; color: var(--ink-1); letter-spacing: .01em; }
.header .spacer { flex: 1; }
.user-info { color: var(--ink-3); font-size: 12px; display: flex; gap: 8px; align-items: center; }
.main { padding: 20px; background: var(--canvas); }
.collapse-btn { padding: 0; }
.aside { transition: width .2s; }
/* 小屏适配（审计#28）：顶栏收紧、用户信息隐藏、主内容区减小内边距 */
@media (max-width: 768px) {
  .header { gap: 8px; padding: 0 10px; }
  .user-info { display: none; }
  .main { padding: 10px; }
}
</style>
