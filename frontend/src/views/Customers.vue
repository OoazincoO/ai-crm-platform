<!-- 客户管理页：支持按关键词/标签搜索、分页浏览客户列表，客户新建/编辑/删除，以及 Excel 导出与导入 -->
<template>
  <div class="page-card">
    <!-- 工具栏：关键词与标签搜索、导出/导入 Excel、新建客户 -->
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="搜索客户姓名 / 公司" clearable style="width: 240px"
        @keyup.enter="search" @clear="search" />
      <!-- 标签筛选改下拉多选（审计#7）：选项来自后端聚合接口，不再手打全名 -->
      <el-select v-model="query.tags" multiple clearable collapse-tags placeholder="按标签筛选"
        style="width: 200px" @change="search">
        <el-option v-for="t in tagOptions" :key="t" :label="t" :value="t" />
      </el-select>
      <el-button type="primary" @click="search">搜索</el-button>
      <span class="spacer" />
      <el-button @click="onExport">导出 Excel</el-button>
      <el-upload :show-file-list="false" accept=".xlsx" :before-upload="onImport" style="display: inline-block">
        <el-button>导入 Excel</el-button>
      </el-upload>
      <el-button type="primary" @click="openCreate">新建客户</el-button>
    </div>

    <!-- 客户列表表格：含等级标签、标签列表与详情/编辑/删除操作 -->
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="name" label="姓名" width="110" />
      <el-table-column prop="company" label="公司" min-width="150" />
      <el-table-column prop="phone" label="电话" width="130" />
      <el-table-column prop="industry" label="行业" width="110" />
      <el-table-column prop="level" label="等级" width="80">
        <template #default="{ row }">
          <el-tag :type="row.level === 'VIP' ? 'danger' : row.level === '重要' ? 'warning' : 'info'">
            {{ row.level }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="标签" min-width="140">
        <template #default="{ row }">
          <el-tag v-for="t in (row.tags_json || [])" :key="t" size="small" style="margin-right: 4px">{{ t }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="160">
        <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="$router.push(`/customers/${row.id}`)">详情</el-button>
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页控件：切换页码时重新加载，切换每页条数时回到第一页搜索 -->
    <el-pagination class="pager" layout="total, prev, pager, next, sizes" :total="total"
      v-model:current-page="query.page" v-model:page-size="query.size" :page-sizes="[10, 20, 50]"
      @current-change="load" @size-change="search" />
  </div>

  <!-- 客户新建/编辑弹窗：标签可多选并可输入创建，负责人下拉仅在有用户数据时显示 -->
  <el-dialog v-model="dialog" :title="form.id ? '编辑客户' : '新建客户'" width="560px">
    <el-form :model="form" label-width="80px">
      <el-form-item label="姓名" required><el-input v-model="form.name" /></el-form-item>
      <el-form-item label="公司"><el-input v-model="form.company" /></el-form-item>
      <el-form-item label="电话"><el-input v-model="form.phone" /></el-form-item>
      <el-form-item label="邮箱"><el-input v-model="form.email" /></el-form-item>
      <el-form-item label="行业"><el-input v-model="form.industry" /></el-form-item>
      <el-form-item label="等级">
        <el-select v-model="form.level" style="width: 100%">
          <el-option v-for="l in CUSTOMER_LEVELS" :key="l" :label="l" :value="l" />
        </el-select>
      </el-form-item>
      <el-form-item label="来源"><el-input v-model="form.source" /></el-form-item>
      <el-form-item label="标签">
        <el-select v-model="form.tags" multiple filterable allow-create default-first-option
          placeholder="输入后回车添加标签" style="width: 100%" />
      </el-form-item>
      <el-form-item v-if="users.length" label="负责人">
        <el-select v-model="form.owner_id" clearable placeholder="默认本人" style="width: 100%">
          <el-option v-for="u in users" :key="u.id" :label="`${u.real_name}（${u.username}）`" :value="u.id" />
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dialog = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="onSave">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { customerApi } from '../api'
import { CUSTOMER_LEVELS, fmtTime, useUserOptions } from '../utils/options'

// 当前页客户列表数据
const rows = ref([])
// 客户总条数（供分页控件使用）
const total = ref(0)
// 列表加载状态
const loading = ref(false)
// 查询条件：keyword 关键词、tags 标签多选（审计#7）、page 页码、size 每页条数
const query = reactive({ keyword: '', tags: [], page: 1, size: 20 })
// 标签筛选下拉的全部选项（后端聚合当前可见客户的标签）
const tagOptions = ref([])
// 是否显示客户新建/编辑弹窗
const dialog = ref(false)
// 保存中状态（审计#29）：防重复提交
const saving = ref(false)
// 客户表单对象（含义：新建/编辑共用，含 id 表示编辑）
const form = reactive({})
// 用户下拉数据与加载方法（供表单中选择负责人；非管理员时为空则不显示该项）
const { users, loadUsers } = useUserOptions()

// 按当前 query 加载客户列表，并更新 rows 与 total（标签多选拼成逗号串传后端）
async function load() {
  loading.value = true
  try {
    const { tags, ...rest } = query
    const res = await customerApi.list({ ...rest, tag: tags.join(',') })
    rows.value = res.items || []
    total.value = res.total || 0
  } finally {
    loading.value = false
  }
}
// 加载标签筛选选项（审计#7）
async function loadTags() {
  const res = await customerApi.tags()
  tagOptions.value = res.items || []
}
// 执行搜索：页码重置为 1 后重新加载
function search() {
  query.page = 1
  load()
}
// 重置客户表单：先填默认值，再用 src（编辑时为行数据）覆盖
function resetForm(src = {}) {
  Object.assign(form, {
    id: null, name: '', company: '', phone: '', email: '', industry: '',
    level: '普通', source: '', tags: [], owner_id: null, ...src
  })
}
// 打开新建客户弹窗
function openCreate() {
  resetForm()
  dialog.value = true
}
// 打开编辑客户弹窗：用行数据填充表单，并把 tags_json 复制为可编辑的 tags 数组
function openEdit(row) {
  resetForm({ ...row, tags: [...(row.tags_json || [])] })
  dialog.value = true
}
// 保存客户：组装请求体（空的可选字段转 null），有 id 走更新、无 id 走新建，成功后关弹窗并刷新列表
async function onSave() {
  if (saving.value) return
  saving.value = true
  try {
  const body = {
    name: form.name, company: form.company || null, phone: form.phone || null,
    email: form.email || null, industry: form.industry || null, level: form.level,
    source: form.source || null, tags: form.tags, owner_id: form.owner_id || null
  }
  if (form.id) await customerApi.update(form.id, body)
  else await customerApi.create(body)
  ElMessage.success('已保存')
  dialog.value = false
  load()
  } finally {
    saving.value = false
  }
}
// 导出 Excel：请求 blob 后生成临时下载链接，触发浏览器下载 customers.xlsx 并释放链接
async function onExport() {
  const blob = await customerApi.exportExcel()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'customers.xlsx'
  a.click()
  URL.revokeObjectURL(url)
  ElMessage.success('已导出（列与导入模板一致）')
}
// 导入 Excel（el-upload 的 before-upload 钩子）：上传文件后按成功/跳过/逐行错误拼提示并刷新列表；返回 false 阻止组件默认上传
async function onImport(file) {
  try {
    const res = await customerApi.importExcel(file)
    let msg = `导入完成：成功 ${res.created} 条，跳过 ${res.skipped} 条`
    if (res.errors && res.errors.length) {
      msg += '；' + res.errors.map((e) => `第 ${e.row} 行：${e.reason}`).join('；')
      ElMessage.warning(msg)
    } else {
      ElMessage.success(msg)
    }
    load()
  } catch (e) { /* 错误提示由 http 拦截器统一处理 */ }
  return false // 阻止 el-upload 默认上传
}
// 删除客户：先弹确认框（文案提示关联校验口径），确认后调用删除接口并刷新列表
async function onDelete(row) {
  await ElMessageBox.confirm(
    `确定删除客户「${row.name}」吗？其跟进记录会一并删除；若名下还有商机或订单，后端会拒绝删除并列明数量。`,
    '提示', { type: 'warning' })
  await customerApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

// 页面挂载后加载客户列表、标签选项与用户下拉
onMounted(() => {
  load()
  loadTags()
  loadUsers()
})
</script>

<style scoped>
.pager { margin-top: 16px; justify-content: flex-end; }
</style>
