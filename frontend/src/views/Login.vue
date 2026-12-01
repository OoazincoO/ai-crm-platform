<!-- 登录页：左侧深色品牌区 + 右侧极简表单，去掉渐变与大圆角；登录成功跳转 redirect 或数据看板 -->
<template>
  <div class="login-wrap">
    <aside class="brand">
      <div class="brand-top">
        <div class="brand-mark">客户赋能平台</div>
        <div class="brand-sub">CRM + AI AGENT</div>
      </div>
      <div class="brand-foot">
        <div class="foot-line">客户经营 · 商机跟进 · 数据看板</div>
        <div class="foot-line dim">《基于Python的AI实践》项目 1</div>
      </div>
    </aside>

    <main class="pane">
      <div class="form-inner">
        <h1>登录工作台</h1>
        <p class="sub">使用团队分配的账号进入</p>

        <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent="onLogin" size="large">
          <el-form-item prop="username">
            <el-input v-model="form.username" placeholder="请输入用户名" prefix-icon="User" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input v-model="form.password" type="password" placeholder="请输入密码" prefix-icon="Lock"
              show-password @keyup.enter="onLogin" />
          </el-form-item>
          <el-button type="primary" class="login-btn" :loading="loading" @click="onLogin">登录</el-button>
        </el-form>

        <div class="demo">
          <div class="demo-title">演示账号</div>
          <div class="demo-row"><span>admin</span><span>admin123</span><em>管理员</em></div>
          <div class="demo-row"><span>manager</span><span>manager123</span><em>部门经理</em></div>
          <div class="demo-row"><span>sales</span><span>sales123</span><em>销售专员</em></div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../store/auth'

// 登录表单：username 用户名、password 密码
const form = reactive({ username: '', password: '' })
// 表单实例：用于提交前触发必填校验
const formRef = ref()
// 必填校验规则：失焦即提示，提交时整体校验一次
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}
// 登录请求中状态（控制登录按钮 loading）
const loading = ref(false)
// 认证状态仓库：执行登录动作
const auth = useAuthStore()
// 路由实例：登录成功后跳转
const router = useRouter()
// 当前路由：读取 redirect 查询参数作为登录后的目标页
const route = useRoute()

// 提交登录：先做必填校验（空值在输入框下方提示，而不是静默无反应），
// 通过后调用仓库登录并跳转 redirect 或 /dashboard，接口错误提示由 http 拦截器统一处理
async function onLogin() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    router.push(route.query.redirect || '/dashboard')
  } catch {
    // 错误提示已由拦截器统一处理
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
/* 左右分栏：左侧只放品牌信息，右侧只放表单，用留白而不是装饰建立质感 */
.login-wrap {
  height: 100vh;
  display: grid;
  grid-template-columns: 1fr 1fr;
  background: var(--surface);
}

.brand {
  position: relative;
  background: #0b1220;
  padding: 56px 52px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.brand::after {
  content: '';
  position: absolute;
  right: 0; top: 0; bottom: 0;
  width: 1px;
  background: rgba(255, 255, 255, .08);
}
.brand-mark {
  font-size: 22px;
  font-weight: 500;
  color: #fff;
  letter-spacing: .06em;
}
.brand-sub {
  margin-top: 10px;
  font-size: 11px;
  letter-spacing: .18em;
  color: rgba(255, 255, 255, .38);
}
.foot-line { font-size: 12px; color: rgba(255, 255, 255, .55); }
.foot-line.dim { color: rgba(255, 255, 255, .28); margin-top: 6px; }

.pane {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px;
}
.form-inner { width: 320px; }

h1 {
  font-size: 20px;
  font-weight: 500;
  color: var(--ink-1);
  letter-spacing: .01em;
  margin: 0 0 6px;
}
.sub { color: var(--ink-4); font-size: 12px; margin: 0 0 28px; }

.login-btn { width: 100%; height: 40px; margin-top: 2px; }

/* 演示账号：用细线分隔、等宽数字，像文档里的附录而不是广告位 */
.demo {
  margin-top: 28px;
  padding-top: 16px;
  border-top: 1px solid var(--line-2);
  font-size: 12px;
}
.demo-title {
  color: var(--ink-3);
  letter-spacing: .02em;
  margin-bottom: 6px;
}
.demo-row {
  display: flex;
  gap: 8px;
  line-height: 1.9;
  color: var(--ink-4);
  font-variant-numeric: tabular-nums;
}
.demo-row span:first-child { width: 70px; color: var(--ink-2); }
.demo-row em { font-style: normal; margin-left: auto; }

@media (max-width: 900px) {
  .login-wrap { grid-template-columns: 1fr; }
  .brand { display: none; }
}
</style>
