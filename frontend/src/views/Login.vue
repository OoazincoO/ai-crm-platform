<!-- 登录页：居中卡片式登录表单（用户名/密码），登录成功后跳转到 redirect 参数指定页或数据看板；底部展示演示账号 -->
<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2>客户赋能平台</h2>
      <p class="sub">CRM + AI 智能体 · 《基于Python的AI实践》项目1</p>
      <el-form :model="form" @submit.prevent="onLogin">
        <el-form-item>
          <el-input v-model="form.username" placeholder="用户名" prefix-icon="User" size="large" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.password" type="password" placeholder="密码" prefix-icon="Lock"
            size="large" show-password @keyup.enter="onLogin" />
        </el-form-item>
        <el-button type="primary" size="large" class="login-btn" :loading="loading" @click="onLogin">
          登 录
        </el-button>
      </el-form>
      <div class="demo">
        演示账号：admin / admin123（管理员）· manager / manager123（经理）· sales / sales123（销售）
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../store/auth'

// 登录表单：username 用户名、password 密码
const form = reactive({ username: '', password: '' })
// 登录请求中状态（控制登录按钮 loading）
const loading = ref(false)
// 认证状态仓库：执行登录动作
const auth = useAuthStore()
// 路由实例：登录成功后跳转
const router = useRouter()
// 当前路由：读取 redirect 查询参数作为登录后的目标页
const route = useRoute()

// 提交登录：用户名或密码为空直接返回；调用仓库登录后跳转 redirect 或 /dashboard，失败提示由 http 拦截器统一处理
async function onLogin() {
  if (!form.username || !form.password) return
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
.login-wrap {
  height: 100vh; display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #001529 0%, #0b3d66 60%, #1677ff 100%);
}
.login-card { width: 400px; padding: 12px 8px; border-radius: 10px; }
.login-card h2 { text-align: center; margin: 8px 0 4px; }
.sub { text-align: center; color: #909399; font-size: 13px; margin-bottom: 22px; }
.login-btn { width: 100%; }
.demo { margin-top: 18px; font-size: 12px; color: #909399; line-height: 1.7; text-align: center; }
</style>
