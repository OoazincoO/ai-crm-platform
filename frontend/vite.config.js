// 文件职责：Vite 构建与开发服务器配置。
// 说明：注册 Vue 插件、设定开发端口为 5173，并把 /api 请求代理到后端服务，避免开发期跨域。
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发环境把 /api 代理到后端 http://localhost:8000；
// 生产构建后 baseURL 仍用相对路径 /api，由部署层（Nginx/后端静态托管）转发。
export default defineConfig({
  // 插件：启用 Vue 单文件组件（.vue）支持
  plugins: [vue()],
  server: {
    // 开发服务器端口
    port: 5173,
    // 显式绑定 IPv4 回环地址：Windows 下 localhost 可能优先解析到 ::1，
    // 只监听 IPv6 时用 127.0.0.1 访问会连不上；固定为 127.0.0.1 后两种写法都能打开
    host: '127.0.0.1',
    // 代理配置：所有以 /api 开头的请求转发到后端 http://localhost:8000
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  }
})
