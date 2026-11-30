<!-- 客户详情页：展示单个客户的基本信息，并以时间线展示跟进记录、支持新增跟进；可一键跳转 AI 工作台分析此客户 -->
<template>
  <div v-loading="loading">
    <!-- 客户基本信息卡：返回列表按钮、跳转 AI 工作台按钮与客户字段描述列表 -->
    <div class="page-card">
      <div class="toolbar">
        <el-button @click="$router.push('/customers')">← 返回客户列表</el-button>
        <span class="spacer" />
        <el-button type="primary" @click="$router.push({ path: '/ai', query: { customer_id: customer.id } })">
          在 AI 工作台分析此客户
        </el-button>
      </div>
      <el-descriptions :column="3" border title="客户基本信息">
        <el-descriptions-item label="姓名">{{ customer.name }}</el-descriptions-item>
        <el-descriptions-item label="公司">{{ customer.company || '-' }}</el-descriptions-item>
        <el-descriptions-item label="等级">{{ customer.level }}</el-descriptions-item>
        <el-descriptions-item label="电话">{{ customer.phone || '-' }}</el-descriptions-item>
        <el-descriptions-item label="邮箱">{{ customer.email || '-' }}</el-descriptions-item>
        <el-descriptions-item label="行业">{{ customer.industry || '-' }}</el-descriptions-item>
        <el-descriptions-item label="来源">{{ customer.source || '-' }}</el-descriptions-item>
        <el-descriptions-item label="负责人ID">{{ customer.owner_id }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ fmtTime(customer.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="标签" :span="3">
          <el-tag v-for="t in (customer.tags_json || [])" :key="t" size="small" style="margin-right: 4px">{{ t }}</el-tag>
          <span v-if="!(customer.tags_json || []).length">-</span>
        </el-descriptions-item>
      </el-descriptions>
    </div>

    <!-- 商机区（审计#3）：详情页不再是死胡同，可直接看/建该客户的商机 -->
    <div class="page-card">
      <div class="toolbar">
        <span class="card-title" style="margin-bottom: 0">商机（{{ custOpps.length }} 个）</span>
        <span class="spacer" />
        <el-button type="primary" @click="$router.push({ path: '/opportunities', query: { customer_id: customer.id } })">
          新建商机
        </el-button>
      </div>
      <el-table v-if="custOpps.length" :data="custOpps" size="small" stripe>
        <el-table-column prop="title" label="商机标题" min-width="160" />
        <el-table-column prop="stage" label="阶段" width="100" />
        <el-table-column label="金额" width="120">
          <template #default="{ row }">{{ fmtMoney(row.amount) }}</template>
        </el-table-column>
        <el-table-column prop="probability" label="概率%" width="80" />
        <el-table-column label="预计成交" width="110">
          <template #default="{ row }">{{ row.expected_close_date ? String(row.expected_close_date).slice(0, 10) : '-' }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="该客户暂无商机" :image-size="50" />
    </div>

    <!-- 订单区（审计#3）：可直接看/建该客户的订单 -->
    <div class="page-card">
      <div class="toolbar">
        <span class="card-title" style="margin-bottom: 0">订单（{{ custOrders.length }} 笔）</span>
        <span class="spacer" />
        <el-button type="primary" @click="$router.push({ path: '/orders', query: { customer_id: customer.id } })">
          新建订单
        </el-button>
      </div>
      <el-table v-if="custOrders.length" :data="custOrders" size="small" stripe>
        <el-table-column prop="order_no" label="订单号" width="190" />
        <el-table-column label="金额" width="120">
          <template #default="{ row }">{{ fmtMoney(row.amount) }}</template>
        </el-table-column>
        <el-table-column label="已回款" width="120">
          <template #default="{ row }">{{ fmtMoney(row.paid_amount || 0) }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90" />
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="该客户暂无订单" :image-size="50" />
    </div>

    <!-- 跟进记录卡：新增跟进表单 + 跟进时间线列表 -->
    <div class="page-card">
      <div class="card-title">跟进记录（{{ follows.length }} 条）</div>
      <el-form :inline="true" :model="followForm" class="follow-form">
        <el-form-item label="跟进内容">
          <el-input v-model="followForm.content" placeholder="记录本次跟进情况" style="width: 380px" />
        </el-form-item>
        <el-form-item label="下次跟进">
          <el-date-picker v-model="followForm.next_time" type="datetime" placeholder="可选"
            value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onAddFollow">添加跟进</el-button>
        </el-form-item>
      </el-form>
      <el-timeline v-if="follows.length">
        <el-timeline-item v-for="f in follows" :key="f.id" :timestamp="fmtTime(f.follow_time || f.created_at)">
          {{ f.content }}
          <span v-if="f.next_time" class="next">（下次跟进：{{ fmtTime(f.next_time) }}）</span>
          <!-- 跟进记录可改可删（审计#4）：写错不再只能补一条更正 -->
          <span class="follow-ops">
            <el-button link type="primary" size="small" @click="openFollowEdit(f)">编辑</el-button>
            <el-button link type="danger" size="small" @click="onFollowDelete(f)">删除</el-button>
          </span>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="暂无跟进记录" :image-size="60" />
    </div>

    <!-- 跟进记录编辑弹窗（审计#4） -->
    <el-dialog v-model="followDialog" title="编辑跟进记录" width="520px">
      <el-form :model="followEditForm" label-width="90px">
        <el-form-item label="跟进内容" required>
          <el-input v-model="followEditForm.content" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="下次跟进">
          <el-date-picker v-model="followEditForm.next_time" type="datetime" placeholder="可选" clearable
            value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="followDialog = false">取消</el-button>
        <el-button type="primary" :loading="followSaving" @click="onFollowSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { customerApi, opportunityApi, orderApi } from '../api'
import { fmtMoney, fmtTime } from '../utils/options'

// 当前路由：用于读取路径参数中的客户 id
const route = useRoute()
// 当前客户 id（来自路由 /customers/:id）
const id = route.params.id
// 页面加载状态
const loading = ref(false)
// 当前客户详情对象
const customer = reactive({})
// 该客户的跟进记录列表
const follows = ref([])
// 该客户的商机/订单列表（审计#3）：从全量可见数据按 customer_id 过滤
const custOpps = ref([])
const custOrders = ref([])
// 新增跟进表单：content 跟进内容、next_time 下次跟进时间（可选）
const followForm = reactive({ content: '', next_time: null })

// 加载客户详情、跟进记录与该客户的商机/订单（审计#3），并管理 loading 状态
async function load() {
  loading.value = true
  try {
    Object.assign(customer, await customerApi.get(id))
    follows.value = await customerApi.follows(id)
    const opps = await opportunityApi.list()
    custOpps.value = (opps.items || []).filter((o) => o.customer_id === Number(id))
    const ords = await orderApi.list({ page: 1, size: 100 })
    custOrders.value = (ords.items || []).filter((o) => o.customer_id === Number(id))
  } finally {
    loading.value = false
  }
}
// 添加跟进：内容为空时警告并返回；成功后清空表单并重新拉取跟进列表
async function onAddFollow() {
  if (!followForm.content.trim()) {
    ElMessage.warning('请填写跟进内容')
    return
  }
  await customerApi.addFollow(id, { content: followForm.content, next_time: followForm.next_time || null })
  ElMessage.success('跟进记录已添加')
  followForm.content = ''
  followForm.next_time = null
  follows.value = await customerApi.follows(id)
}

// 跟进记录编辑弹窗（审计#4）：是否显示、表单、保存中状态
const followDialog = ref(false)
const followEditForm = reactive({ id: null, content: '', next_time: null })
const followSaving = ref(false)
// 打开跟进编辑弹窗：用记录数据填充表单（next_time 转本地字符串格式供日期控件回显）
function openFollowEdit(f) {
  followEditForm.id = f.id
  followEditForm.content = f.content
  followEditForm.next_time = f.next_time ? String(f.next_time).replace(' ', 'T').slice(0, 19) : null
  followDialog.value = true
}
// 保存跟进修改：成功后关弹窗并刷新跟进列表
async function onFollowSave() {
  if (!followEditForm.content.trim()) {
    ElMessage.warning('请填写跟进内容')
    return
  }
  followSaving.value = true
  try {
    await customerApi.updateFollow(id, followEditForm.id, {
      content: followEditForm.content, next_time: followEditForm.next_time || null
    })
    ElMessage.success('跟进记录已更新')
    followDialog.value = false
    follows.value = await customerApi.follows(id)
  } finally {
    followSaving.value = false
  }
}
// 删除跟进记录：先弹确认框，确认后调用删除接口并刷新列表
async function onFollowDelete(f) {
  await ElMessageBox.confirm('确定删除这条跟进记录吗？', '提示', { type: 'warning' })
  await customerApi.removeFollow(id, f.id)
  ElMessage.success('已删除')
  follows.value = await customerApi.follows(id)
}

// 页面挂载后加载客户详情
onMounted(load)
</script>

<style scoped>
.card-title { font-weight: 600; margin-bottom: 14px; }
.follow-form { margin-bottom: 8px; }
.next { color: #909399; font-size: 13px; }
.follow-ops { margin-left: 8px; }
</style>
