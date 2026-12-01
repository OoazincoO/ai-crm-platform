<!-- 商机管理页：提供看板视图（按阶段分列）与列表视图两种展示，均可直接下拉推进商机阶段；支持商机新建/编辑/删除 -->
<template>
  <div>
    <div class="page-card">
      <!-- 工具栏：视图切换、商机总数与预计金额汇总、新建商机 -->
      <div class="toolbar">
        <el-radio-group v-model="viewMode">
          <el-radio-button value="board">看板视图</el-radio-button>
          <el-radio-button value="list">列表视图</el-radio-button>
        </el-radio-group>
        <span class="spacer" />
        <!-- 列表终态过滤开关（审计#10）：默认隐藏已成交/流失，打开后显示全部 -->
        <el-switch v-if="viewMode === 'list'" v-model="showClosed" active-text="显示已关闭" />
        <span class="hint">共 {{ rows.length }} 个商机 · 预计金额 {{ fmtMoney(totalAmount) }}</span>
        <el-button type="primary" @click="openCreate">新建商机</el-button>
      </div>

      <!-- 看板视图：按阶段分列 -->
      <div v-if="viewMode === 'board'" class="board" v-loading="loading">
        <div v-for="stage in OPP_STAGES" :key="stage" class="board-col">
          <div class="board-head">{{ stage }}（{{ byStage(stage).length }}）</div>
          <div v-for="o in byStage(stage)" :key="o.id" class="board-card">
            <div class="board-title">{{ o.title }}</div>
            <div class="board-meta">{{ customerName(o.customer_id) }}</div>
            <div class="board-meta">{{ fmtMoney(o.amount) }} · 成交概率 {{ o.probability }}%</div>
            <el-select :model-value="o.stage" size="small" style="width: 100%; margin-top: 6px"
              @change="(s) => onStageChange(o, s)">
              <el-option v-for="s in OPP_STAGES" :key="s" :label="`推进到：${s}`" :value="s" />
            </el-select>
          </div>
          <el-empty v-if="!byStage(stage).length" description="无" :image-size="40" />
        </div>
      </div>

      <!-- 列表视图（默认过滤终态，审计#10） -->
      <el-table v-else :data="displayRows" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="title" label="商机标题" min-width="180" />
        <el-table-column label="客户" width="130">
          <template #default="{ row }">{{ customerName(row.customer_id) }}</template>
        </el-table-column>
        <el-table-column label="阶段" width="170">
          <template #default="{ row }">
            <el-select :model-value="row.stage" size="small" @change="(s) => onStageChange(row, s)">
              <el-option v-for="s in OPP_STAGES" :key="s" :label="s" :value="s" />
            </el-select>
            <div v-if="row.stage === '流失' && row.lose_reason" class="lose-reason">流失原因：{{ row.lose_reason }}</div>
          </template>
        </el-table-column>
        <el-table-column label="金额" width="120">
          <template #default="{ row }">{{ fmtMoney(row.amount) }}</template>
        </el-table-column>
        <el-table-column prop="probability" label="概率%" width="80" />
        <el-table-column label="预计成交" width="120">
          <template #default="{ row }">{{ row.expected_close_date ? String(row.expected_close_date).slice(0, 10) : '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="onDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 商机新建/编辑弹窗：含客户选择、阶段、金额、成交概率滑杆与预计成交日期 -->
    <el-dialog v-model="dialog" :title="form.id ? '编辑商机' : '新建商机'" width="540px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="客户" required>
          <!-- 客户下拉改远程搜索（审计#30）：输入关键词按需查询，不再受前 100 条限制 -->
          <el-select v-model="form.customer_id" filterable remote :remote-method="searchCustomers"
            :loading="customerLoading" placeholder="输入姓名/公司搜索客户" style="width: 100%">
            <el-option v-for="c in customers" :key="c.id" :label="`${c.name}（${c.company || ''}）`" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" required><el-input v-model="form.title" /></el-form-item>
        <el-form-item label="阶段">
          <el-select v-model="form.stage" style="width: 100%">
            <el-option v-for="s in OPP_STAGES" :key="s" :label="s" :value="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="金额"><el-input-number v-model="form.amount" :min="0" :step="1000" style="width: 100%" /></el-form-item>
        <el-form-item label="成交概率%">
          <el-slider v-model="form.probability" :min="0" :max="100" show-input />
        </el-form-item>
        <el-form-item v-if="form.stage === '流失'" label="流失原因">
          <el-input v-model="form.lose_reason" placeholder="选填，如：预算不足 / 选了竞品" />
        </el-form-item>
        <el-form-item label="预计成交">
          <el-date-picker v-model="form.expected_close_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { opportunityApi } from '../api'
import { OPP_STAGES, fmtMoney, useCustomerOptions } from '../utils/options'

// 当前路由：用于读取客户详情页/AI 推荐带过来的 customer_id 预填参数（审计#3/#21）
const route = useRoute()
// 全部商机列表数据
const rows = ref([])
// 列表加载状态
const loading = ref(false)
// 当前视图模式：board 看板视图 / list 列表视图
const viewMode = ref('board')
// 列表是否显示已关闭（成交/流失）商机（审计#10），默认不显示
const showClosed = ref(false)
// 列表视图实际展示行：默认过滤终态，打开 showClosed 后显示全部
const displayRows = computed(() =>
  showClosed.value ? rows.value : rows.value.filter((o) => !['成交', '流失'].includes(o.stage)))
// 是否显示商机新建/编辑弹窗
const dialog = ref(false)
// 保存中状态（审计#29）：防重复提交
const saving = ref(false)
// 商机表单对象（新建/编辑共用，含 id 表示编辑）
const form = reactive({})
// 客户下拉数据与远程搜索方法（用于显示客户名与表单选客户，审计#30）
const { customers, customerLoading, searchCustomers, loadCustomers, ensureCustomer } = useCustomerOptions()

// 全部商机的预计金额合计
const totalAmount = computed(() => rows.value.reduce((s, o) => s + (o.amount || 0), 0))
// 按阶段筛选商机（供看板视图分列展示）
function byStage(stage) {
  return rows.value.filter((o) => o.stage === stage)
}
// 根据客户 id 查找客户姓名，找不到时返回 #id
function customerName(id) {
  return customers.value.find((c) => c.id === id)?.name || `#${id}`
}

// 加载全部商机列表并更新 rows
async function load() {
  loading.value = true
  try {
    const res = await opportunityApi.list()
    rows.value = res.items || []
  } finally {
    loading.value = false
  }
}
// 推进商机阶段：阶段未变直接返回；推进到「流失」时先弹窗可选填流失原因（审计#10），
// 取消弹窗则不推进；调用专用接口后用返回值更新该行（概率由后端自动调整）并提示
async function onStageChange(row, stage) {
  if (stage === row.stage) return
  let loseReason = null
  if (stage === '流失') {
    try {
      const { value } = await ElMessageBox.prompt('可填写流失原因（选填，直接确认也可）', '商机流失', {
        confirmButtonText: '确认流失', cancelButtonText: '取消',
        inputPlaceholder: '如：预算不足 / 选了竞品 / 需求取消'
      })
      loseReason = value || null
    } catch {
      return // 取消则不推进，下拉会随行数据自动回弹
    }
  }
  const updated = await opportunityApi.updateStage(row.id, stage, undefined, loseReason)
  Object.assign(row, updated)
  ElMessage.success(`商机已推进到「${stage}」，概率自动调整为 ${updated.probability}%`)
}
// 重置商机表单：先填默认值（阶段「初次接触」、概率 10），再用 src（编辑时为行数据）覆盖
function resetForm(src = {}) {
  Object.assign(form, {
    id: null, customer_id: null, title: '', stage: '初次接触',
    amount: 0, probability: 10, lose_reason: null, expected_close_date: null, ...src
  })
}
// 打开新建商机弹窗
function openCreate() {
  resetForm()
  dialog.value = true
}
// 打开编辑商机弹窗：用行数据填充表单
function openEdit(row) {
  resetForm({ ...row })
  dialog.value = true
}
// 保存商机：组装请求体（预计成交日期为空转 null），有 id 走更新、无 id 走新建，成功后关弹窗并刷新列表
async function onSave() {
  if (saving.value) return
  saving.value = true
  try {
  const body = {
    customer_id: form.customer_id, title: form.title, stage: form.stage,
    amount: form.amount, probability: form.probability,
    lose_reason: form.stage === '流失' ? (form.lose_reason || null) : null,
    expected_close_date: form.expected_close_date || null
  }
  if (form.id) await opportunityApi.update(form.id, body)
  else await opportunityApi.create(body)
  ElMessage.success('已保存')
  dialog.value = false
  load()
  } finally {
    saving.value = false
  }
}
// 删除商机：先弹确认框，确认后调用删除接口并刷新列表
async function onDelete(row) {
  await ElMessageBox.confirm(`确定删除商机「${row.title}」吗？`, '提示', { type: 'warning' })
  await opportunityApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

// 页面挂载后加载商机列表与客户下拉；带 customer_id 跳转过来时预填并直接打开新建弹窗（审计#3）
onMounted(() => {
  load()
  loadCustomers()
  const cid = Number(route.query.customer_id)
  if (cid) {
    resetForm({ customer_id: cid, title: route.query.title ? String(route.query.title) : '' })
    ensureCustomer(cid) // 远程搜索模式下保证下拉回显该客户（审计#30）
    dialog.value = true
  }
})
</script>

<style scoped>
.hint { color: var(--ink-4); font-size: 12px; }
/* 看板：列用浅灰底 + 发丝边，卡片去掉阴影靠边框区分，整体更接近 Linear 的克制感 */
.board { display: flex; gap: 12px; overflow-x: auto; align-items: flex-start; padding-bottom: 4px; }
.board-col {
  flex: 0 0 236px;
  background: var(--canvas);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  padding: 10px;
  min-height: 200px;
}
.board-head {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-3);
  letter-spacing: .02em;
  margin-bottom: 10px;
  padding-left: 2px;
}
.board-card {
  background: var(--surface);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  padding: 10px 12px;
  margin-bottom: 8px;
  transition: border-color .15s ease;
}
.board-card:hover { border-color: #cfd4db; }
.board-title { font-size: 13px; font-weight: 500; color: var(--ink-1); margin-bottom: 4px; }
.board-meta { color: var(--ink-3); font-size: 12px; font-variant-numeric: tabular-nums; }
.lose-reason { color: var(--bad); font-size: 12px; margin-top: 4px; }
</style>
