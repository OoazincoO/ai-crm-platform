// 文件职责：前端应用入口文件。
// 说明：创建 Vue 应用实例，注册 Pinia 状态管理、Vue Router 路由、Element Plus 组件库及其全部图标，并挂载到 index.html 的 #app 节点。
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
// 全局设计基准：必须在 Element Plus 样式之后引入，才能覆盖其默认令牌
import './styles/theme.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import App from './App.vue'
import router from './router'

// 创建应用根实例（根组件为 App.vue）
const app = createApp(App)
// 全局注册 Element Plus 的全部图标组件，之后模板中可直接按图标名使用
for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}
// 安装 Pinia 状态管理
app.use(createPinia())
// 安装路由
app.use(router)
// 安装 Element Plus 组件库
app.use(ElementPlus)
// 挂载到页面 #app 元素上
app.mount('#app')
