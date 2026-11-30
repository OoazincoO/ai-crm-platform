<!-- 订单管理页：按状态筛选订单列表，行内可直接改订单状态；支持新建订单（金额由后端按单价×数量计算）与通过抽屉查看/新增回款记录 -->
<template>
  <div class="page-card">
    <!-- 工具栏：状态筛选下拉 + 新建订单 -->
    <div class="toolbar">
      <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 150px" @change="searchOrders">
        <el-option v-for="s in ORDER_STATUSES" :key="s" :label="s" :value="s" />
      </el-select>
      <span class="spacer" />
      <el-button type="primary" @click="dialog = true">新建订单</el-button>
    </div>

    <!-- 订单列表表格：含客户/商品名映射、已回款金额、行内状态下拉与回款记录入口 -->
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="order_no" label="订单号" width="180" />
      <el-table-column label="客户" width="120">
        <template #default="{ row }">{{ customerName(row.customer_id) }}</template>
      </el-table-column>
      <el-table-column label="商品" min-width="150">
        <template #default="{ row }">{{ productName(row.product_id) }}</template>
      </el-table-column>
      <el-table-column prop="quantity" label="数量" width="70" />
      <el-table-column label="金额" width="120">
        <template #default="{ row }">{{ fmtMoney(row.amount) }}</template>
      </el-table-column>
      <el-table-column label="已回款" width="150">
        <template #default="{ row }">
          {{ fmtMoney(row.paid_amount || 0) }}
          <!-- 部分回款标识（审计#12）：已回一部分但未付清时标出 -->
          <el-tag v-if="(row.paid_amount || 0) > 0 && (row.unpaid_amount || 0) > 0" size="small" type="warning">部分回款</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="未回款" width="120">
        <template #default="{ row }">{{ fmtMoney(row.unpaid_amount || 0) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="140">
        <template #default="{ row }">
          <el-select :model-value="row.status" size="small" @change="(s) => onStatusChange(row, s)">
            <el-option v-for="s in ORDER_STATUSES" :key="s" :label="s" :value="s" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="160">
        <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="170" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openPayments(row)">回款记录</el-button>
          <!-- 删除入口（审计#15）：仅待付款且无回款的订单显示，最终以后端校验为准 -->
          <el-button v-if="row.status === '待付款' && !(row.paid_amount > 0)" link type="danger"
            @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页控件（审计#15） -->
    <el-pagination class="pager" layout="total, prev, pager, next, sizes" :total="total"
      v-model:current-page="page" v-model:page-size="size" :page-sizes="[10, 20, 50]"
      @current-change="load" @size-change="searchOrders" />

    <!-- 新建订单 -->
    <el-dialog v-model="dialog" title="新建订单" width="520px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="客户" required>
          <!-- 客户下拉改远程搜索（审计#30） -->
          <el-select v-model="form.customer_id" filterable remote :remote-method="searchCustomers"
            :loading="customerLoading" placeholder="输入姓名/公司搜索客户" style="width: 100%">
            <el-option v-for="c in customers" :key="c.id" :label="`${c.name}（${c.company || ''}）`" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="商品" required>
          <el-select v-model="form.product_id" filterable style="width: 100%">
            <!-- 下单下拉只列在售商品（审计#14）；商品名展示仍用全量 products 映射 -->
            <el-option v-for="p in orderableProducts" :key="p.id" :label="`${p.name} · ${fmtMoney(p.price)}`" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="数量">
          <el-input-number v-model="form.quantity" :min="1" style="width: 100%" />
        </el-form-item>
        <div class="hint">金额由后端按商品单价 × 数量自动计算</div>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onCreate">创建</el-button>
      </template>
    </el-dialog>

    <!-- 回款记录 -->
    <el-drawer v-model="payDrawer" :title="`回款记录 · ${currentOrder?.order_no || ''}`" size="480px">
      <el-table :data="payments" size="small" stripe>
        <el-table-column label="金额" width="120">
          <template #default="{ row }">{{ fmtMoney(row.amount) }}</template>
        </el-table-column>
        <el-table-column prop="method" label="方式" width="100" />
        <el-table-column prop="remark" label="备注" />
        <el-table-column label="时间" width="150">
          <template #default="{ row }">{{ fmtTime(row.pay_time) }}</template>
        </el-table-column>
      </el-table>
      <el-divider>新增回款</el-divider>
      <el-form :model="payForm" label-width="70px">
        <el-form-item label="金额"><el-input-number v-model="payForm.amount" :min="0" :step="100" style="width: 100%" /></el-form-item>
        <el-form-item label="方式">
          <el-select v-model="payForm.method" style="width: 100%">
            <el-option v-for="m in PAY_METHODS" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="payForm.remark" /></el-form-item>
        <el-button type="primary" :loading="paySaving" @click="onAddPayment">添加回款</el-button>
      </el-form>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { orderApi } from '../api'
import { ORDER_STATUSES, PAY_METHODS, fmtMoney, fmtTime, useCustomerOptions, useProductOptions } from '../utils/options'

// 当前路由：用于读取客户详情页带过来的 customer_id 预填参数（审计#3）
const route = useRoute()
// 当前筛选条件下的订单列表数据
const rows = ref([])
// 订单总条数与分页（审计#15）
const total = ref(0)
const page = ref(1)
const size = ref(20)
// 列表加载状态
const loading = ref(false)
// 状态筛选值（为空表示全部状态）
const statusFilter = ref('')
// 是否显示新建订单弹窗
const dialog = ref(false)
// 创建/登记回款中状态（审计#29）：防重复提交
const saving = ref(false)
const paySaving = ref(false)
// 新建订单表单：customer_id 客户、product_id 商品、quantity 数量（金额由后端计算）
const form = reactive({ customer_id: null, product_id: null, quantity: 1 })
// 是否显示回款记录抽屉
const payDrawer = ref(false)
// 当前查看回款的订单对象
const currentOrder = ref(null)
// 当前订单的回款记录列表
const payments = ref([])
// 新增回款表单：amount 金额、method 方式（默认银行转账）、remark 备注
const payForm = reactive({ amount: 0, method: '银行转账', remark: '' })
// 客户下拉数据与远程搜索方法（用于显示客户名与新建订单选客户，审计#30）
const { customers, customerLoading, searchCustomers, loadCustomers, ensureCustomer } = useCustomerOptions()
// 商品下拉数据与加载方法（用于显示商品名与新建订单选商品）
const { products, loadProducts } = useProductOptions()

// 可下单商品（审计#14）：仅在售（status===1），与后端禁下单校验口径一致
const orderableProducts = computed(() => products.value.filter((p) => p.status === 1))

// 根据客户 id 查找客户姓名，找不到时返回 #id
function customerName(id) {
  return customers.value.find((c) => c.id === id)?.name || `#${id}`
}
// 根据商品 id 查找商品名称，找不到时返回 #id
function productName(id) {
  return products.value.find((p) => p.id === id)?.name || `#${id}`
}

// 按当前状态筛选与分页加载订单列表并更新 rows / total
async function load() {
  loading.value = true
  try {
    const res = await orderApi.list({
      status: statusFilter.value || undefined, page: page.value, size: size.value
    })
    rows.value = res.items || [] // 已回款金额由后端聚合字段 paid_amount 直接返回
    total.value = res.total || 0
  } finally {
    loading.value = false
  }
}
// 换筛选条件/每页条数时回到第一页再加载
function searchOrders() {
  page.value = 1
  load()
}
// 删除订单（审计#15）：先弹确认框，确认后调用删除接口并刷新列表
async function onDelete(row) {
  await ElMessageBox.confirm(`确定删除订单「${row.order_no}」吗？仅误建的待付款订单应走删除，已履约订单请走取消。`, '提示', { type: 'warning' })
  await orderApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}
// 创建订单：提交客户/商品/数量，成功后关弹窗并刷新列表
async function onCreate() {
  if (saving.value) return
  saving.value = true
  try {
    await orderApi.create({ customer_id: form.customer_id, product_id: form.product_id, quantity: form.quantity })
    ElMessage.success('订单已创建')
    dialog.value = false
    load()
  } finally {
    saving.value = false
  }
}
// 修改订单状态：调用接口后用返回值更新该行并提示
async function onStatusChange(row, status) {
  const updated = await orderApi.updateStatus(row.id, status)
  Object.assign(row, updated)
  ElMessage.success(`订单状态已改为「${status}」`)
}
// 打开回款抽屉：记录当前订单、拉取其回款列表，并把新增回款金额预填为未回款差额（不小于 0）
async function openPayments(row) {
  currentOrder.value = row
  payments.value = await orderApi.payments(row.id)
  payForm.amount = Math.max(0, (row.amount || 0) - (row.paid_amount || 0))
  payDrawer.value = true
}
// 新增回款：提交回款表单（备注为空转 null），成功后刷新回款列表与订单列表
async function onAddPayment() {
  if (paySaving.value) return
  paySaving.value = true
  try {
    await orderApi.addPayment(currentOrder.value.id, {
      amount: payForm.amount, method: payForm.method, remark: payForm.remark || null
    })
    ElMessage.success('回款已记录')
    payments.value = await orderApi.payments(currentOrder.value.id)
    load() // 刷新列表，paid_amount 由后端重新聚合
  } finally {
    paySaving.value = false
  }
}

// 页面挂载后加载订单列表与客户、商品下拉；带 customer_id 跳转过来时预填并直接打开新建弹窗（审计#3）
onMounted(() => {
  load()
  loadCustomers()
  loadProducts()
  const cid = Number(route.query.customer_id)
  if (cid) {
    form.customer_id = cid
    ensureCustomer(cid) // 远程搜索模式下保证下拉回显该客户（审计#30）
    dialog.value = true
  }
})
</script>

<style scoped>
.hint { color: #909399; font-size: 13px; padding-left: 80px; }
.pager { margin-top: 16px; justify-content: flex-end; }
</style>
