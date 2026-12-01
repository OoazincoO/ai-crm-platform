<!-- 数据看板页：展示个人业绩指标卡、待办提醒，以及转化漏斗、商机阶段分布、月度趋势、部门业绩四组图表 -->
<template>
  <div v-loading="loading">
    <!-- 个人业绩指标卡 -->
    <el-row :gutter="16">
      <el-col :xs="24" :sm="12" :md="6" :span="6" v-for="card in cards" :key="card.label">
        <div class="stat-card">
          <div class="stat-label">{{ card.label }}</div>
          <div class="stat-value">{{ card.value }}</div>
        </div>
      </el-col>
    </el-row>

    <!-- 待办提醒（加分项：跟进到期 / 商机预计成交 / 待付款订单） -->
    <div class="page-card" style="margin-bottom: 16px">
      <div class="card-title">待办提醒（共 {{ reminders.length }} 条）<span class="click-hint">点击任意一行直达处理</span></div>
      <el-empty v-if="!reminders.length" description="暂无待办提醒" :image-size="60" />
      <!-- 提醒整行可点击（审计#17）：按 type + related_id 直达对应详情/页面 -->
      <el-table v-else :data="reminders" size="small" stripe class="reminder-table" @row-click="onReminderClick">
        <el-table-column label="类型" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="row.type === 'follow' ? 'warning' : row.type === 'opportunity' ? 'success' : 'danger'">
              {{ { follow: '跟进到期', opportunity: '商机成交', unpaid_order: '待付款' }[row.type] || row.type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="事项" min-width="200" />
        <el-table-column prop="detail" label="说明" min-width="220" />
        <el-table-column label="到期" width="150">
          <template #default="{ row }">
            <span :style="{ color: row.overdue ? '#f56c6c' : '#606266' }">
              {{ row.due_date }}（{{ row.overdue ? `已过期 ${-row.days_left} 天` : row.days_left === 0 ? '今天' : `${row.days_left} 天后` }}）
            </span>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 图表区第一行：转化漏斗 + 商机阶段分布饼图 -->
    <el-row :gutter="16">
      <el-col :xs="24" :sm="24" :lg="12" :span="12">
        <div class="page-card">
          <div class="card-title">转化漏斗（客户 → 商机 → 成交）</div>
          <Chart :option="funnelOption" />
          <div class="rate-line">
            客户→商机转化率 {{ fmtRate(conversion.customer_to_opportunity_rate) }} ·
            商机赢单率 {{ fmtRate(conversion.opportunity_win_rate) }}
          </div>
        </div>
      </el-col>
      <el-col :xs="24" :sm="24" :lg="12" :span="12">
        <div class="page-card">
          <div class="card-title">商机阶段分布</div>
          <Chart :option="stageOption" />
        </div>
      </el-col>
    </el-row>

    <!-- 图表区第二行：月度趋势（柱+线双轴） + 部门业绩柱状图与成员明细表 -->
    <el-row :gutter="16">
      <el-col :xs="24" :sm="24" :lg="12" :span="12">
        <div class="page-card">
          <div class="card-title">月度趋势（近 6 个月销售额 / 新增商机）</div>
          <Chart :option="trendOption" />
        </div>
      </el-col>
      <el-col :xs="24" :sm="24" :lg="12" :span="12">
        <div class="page-card">
          <div class="card-title">部门业绩（总销售额 {{ fmtMoney(department.total_sales) }}）</div>
          <Chart :option="deptOption" />
          <el-table :data="department.members" size="small" stripe>
            <el-table-column prop="real_name" label="成员" />
            <el-table-column prop="customer_count" label="客户数" width="80" />
            <el-table-column prop="order_count" label="订单数" width="80" />
            <el-table-column label="销售额">
              <template #default="{ row }">{{ fmtMoney(row.sales_amount) }}</template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Chart from '../components/Chart.vue'
import { reminderApi, statsApi } from '../api'
import { fmtMoney, fmtRate } from '../utils/options'

// 路由实例：提醒行点击跳转（审计#17）
const router = useRouter()
// 页面加载状态
const loading = ref(false)
// 个人业绩数据（客户数、订单数、销售额、成交数与转化率）
const personal = reactive({})
// 转化漏斗数据（客户总数、已建商机/已下单客户数、成交商机数及两段转化率）
const conversion = reactive({})
// 部门业绩数据：members 为成员明细数组，total_sales 为部门总销售额
const department = reactive({ members: [], total_sales: 0 })
// 商机阶段分布数据项（每项含 stage 与 count）
const stageItems = ref([])
// 月度趋势数据项（每项含 month、sales_amount、opportunity_count）
const trendItems = ref([])
// 待办提醒列表
const reminders = ref([])

// 顶部四张个人业绩指标卡的文案与取值（由 personal / conversion 派生）
const cards = computed(() => [
  { label: '我的客户数', value: personal.customer_count ?? '-' },
  { label: '我的订单数', value: personal.order_count ?? '-' },
  { label: '我的销售额', value: fmtMoney(personal.sales_amount) },
  { label: '商机成交转化率', value: `${personal.won_count ?? 0} 单成交 · ${fmtRate(personal.conversion_rate)}` }
])

// 转化漏斗图的 ECharts 配置（由 conversion 数据派生）
const funnelOption = computed(() => ({
  tooltip: { trigger: 'item' },
  series: [{
    type: 'funnel', left: '15%', width: '70%',
    label: { show: true, position: 'inside', formatter: '{b}: {c}' },
    data: [
      { name: '客户总数', value: conversion.customer_total || 0 },
      { name: '已建商机客户', value: conversion.with_opportunity || 0 },
      { name: '已下单客户', value: conversion.with_order || 0 },
      { name: '成交商机', value: conversion.won_total || 0 }
    ]
  }]
}))

// 商机阶段分布环形图的 ECharts 配置（由 stageItems 派生）
const stageOption = computed(() => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} 个（{d}%）' },
  legend: { bottom: 0 },
  series: [{
    type: 'pie', radius: ['40%', '68%'],
    label: { formatter: '{b} {c}' },
    data: stageItems.value.map((i) => ({ name: i.stage, value: i.count }))
  }]
}))

// 月度趋势图的 ECharts 配置：销售额为柱状（左轴）、新增商机为折线（右轴），由 trendItems 派生
const trendOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: ['销售额', '新增商机'] },
  xAxis: { type: 'category', data: trendItems.value.map((i) => i.month) },
  yAxis: [{ type: 'value', name: '销售额(元)' }, { type: 'value', name: '商机数' }],
  series: [
    { name: '销售额', type: 'bar', data: trendItems.value.map((i) => i.sales_amount), itemStyle: { color: '#1677ff' } },
    { name: '新增商机', type: 'line', yAxisIndex: 1, data: trendItems.value.map((i) => i.opportunity_count), itemStyle: { color: '#fa8c16' } }
  ]
}))

// 部门业绩柱状图的 ECharts 配置（按成员展示销售额，由 department.members 派生）
const deptOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: department.members.map((m) => m.real_name) },
  yAxis: { type: 'value', name: '销售额(元)' },
  series: [{
    type: 'bar', data: department.members.map((m) => m.sales_amount),
    itemStyle: { color: '#52c41a' }, label: { show: true, position: 'top' }
  }]
}))

// 提醒行点击跳转（审计#17）：后端每条提醒都带 related_id——
// follow 的 related_id 是客户 id → 客户详情；opportunity 是商机 id、unpaid_order 是订单 id → 对应管理页
function onReminderClick(row) {
  if (row.type === 'follow') router.push(`/customers/${row.related_id}`)
  else if (row.type === 'opportunity') router.push('/opportunities')
  else if (row.type === 'unpaid_order') router.push('/orders')
}

// 页面挂载：并行拉取个人/转化/部门/阶段/趋势五项统计与待办提醒（提醒接口失败时降级为空列表），分别填入对应状态
onMounted(async () => {
  loading.value = true
  try {
    const [p, c, d, s, t, r] = await Promise.all([
      statsApi.personal(), statsApi.conversion(), statsApi.department(),
      statsApi.opportunityStage(), statsApi.monthlyTrend(6),
      reminderApi.list().catch(() => ({ items: [] }))
    ])
    Object.assign(personal, p)
    Object.assign(conversion, c)
    Object.assign(department, d)
    stageItems.value = s.items || []
    trendItems.value = t.items || []
    reminders.value = r.items || []
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
/* 指标卡：直角发丝边，不用阴影；标签小字距 + 数字大字号等宽，靠字重和字号建立层级 */
.stat-card {
  background: var(--surface);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  padding: 16px 18px;
  margin-bottom: 14px;
}
.stat-label {
  color: var(--ink-3);
  font-size: 12px;
  letter-spacing: .02em;
}
.stat-value {
  font-size: 26px;
  font-weight: 500;
  color: var(--ink-1);
  margin-top: 6px;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}
.rate-line {
  color: var(--ink-4);
  font-size: 12px;
  text-align: center;
  padding-top: 4px;
}
.click-hint { color: var(--ink-4); font-size: 12px; font-weight: 400; margin-left: 8px; }
.reminder-table :deep(.el-table__row) { cursor: pointer; }
</style>
