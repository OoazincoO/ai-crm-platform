<!-- 根组件：仅提供路由出口 <router-view />。页面级通用样式（卡片、工具栏）统一放在 src/styles/theme.css -->
<template>
  <router-view />
</template>

<style>
/* 全局基础：占满视口、统一字体与页面底色。具体视觉规范见 styles/theme.css */
html, body, #app {
  height: 100%;
  margin: 0;
  font-family: -apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  background: var(--canvas, #f7f8fa);
}
</style>
