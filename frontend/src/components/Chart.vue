<!-- 通用图表组件：对 ECharts 的薄封装，接收 option 配置渲染图表，自动处理配置变化重绘、窗口缩放与销毁 -->
<template>
  <!-- 图表挂载容器：高度由 height 属性控制，宽度占满父容器 -->
  <div ref="el" :style="{ height, width: '100%' }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

// 组件属性：option 为 ECharts 配置对象；height 为图表高度，默认 320px
const props = defineProps({
  option: { type: Object, default: () => ({}) },
  height: { type: String, default: '320px' }
})

// 图表容器 DOM 引用
const el = ref(null)
// ECharts 实例（首次渲染时懒创建，后续复用）
let chart = null

// 渲染/更新图表：容器不存在则跳过；首次调用时初始化实例，随后以新 option 全量更新
function render() {
  if (!el.value) return
  if (!chart) chart = echarts.init(el.value)
  chart.setOption(props.option, true)
}

// 组件挂载后首次渲染，并监听窗口缩放以自适应尺寸
onMounted(() => {
  render()
  window.addEventListener('resize', onResize)
})
// 深度监听 option 变化，数据更新时自动重绘
watch(() => props.option, render, { deep: true })
// 组件卸载前移除缩放监听并销毁图表实例，释放资源
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart?.dispose()
})

// 窗口缩放回调：让图表跟随容器尺寸重新计算大小
function onResize() {
  chart?.resize()
}
</script>
