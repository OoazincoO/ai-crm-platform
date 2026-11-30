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
/* 移动端基本适配（审计#28）：卡片内边距收紧；表格容器允许横向滚动，避免小屏挤压变形 */
@media (max-width: 768px) {
  .page-card { padding: 10px; }
  .el-table { overflow-x: auto; }
}
</style>
