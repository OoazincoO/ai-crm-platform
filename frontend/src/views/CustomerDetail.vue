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
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="暂无跟进记录" :image-size="60" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { customerApi } from '../api'
import { fmtTime } from '../utils/options'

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
// 新增跟进表单：content 跟进内容、next_time 下次跟进时间（可选）
const followForm = reactive({ content: '', next_time: null })

// 加载客户详情与跟进记录，并管理 loading 状态
async function load() {
  loading.value = true
  try {
    Object.assign(customer, await customerApi.get(id))
    follows.value = await customerApi.follows(id)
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

// 页面挂载后加载客户详情
onMounted(load)
</script>

<style scoped>
.card-title { font-weight: 600; margin-bottom: 14px; }
.follow-form { margin-bottom: 8px; }
.next { color: #909399; font-size: 13px; }
</style>
