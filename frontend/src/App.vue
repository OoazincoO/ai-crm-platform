<!-- 根组件：仅提供路由出口 <router-view />，并定义全局基础样式与通用工具类（.page-card / .toolbar） -->
<template>
  <router-view />
</template>

<style>
/* 全局样式：让根容器占满视口高度，统一字体与页面背景色 */
html, body, #app {
  height: 100%;
  margin: 0;
  font-family: -apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  background: #f5f7fa;
}
/* 通用卡片容器：各业务页面统一使用的白色圆角卡片 */
.page-card {
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
/* 通用工具栏：横向弹性布局，常用于页面顶部的筛选、搜索与操作按钮区 */
.toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
/* 工具栏占位弹簧：将后续元素推到右侧 */
.toolbar .spacer { flex: 1; }
</style>
