<!-- 商品管理页：展示商品列表（名称、分类、价格、描述、上架状态），支持商品新建/编辑/删除；写操作权限由后端按角色控制 -->
<template>
  <div class="page-card">
    <!-- 工具栏：权限提示 + 新建商品 -->
    <div class="toolbar">
      <span class="hint">商品写操作仅管理员 / 部门经理可用</span>
      <span class="spacer" />
      <el-button type="primary" @click="openCreate">新建商品</el-button>
    </div>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="name" label="商品名称" min-width="160" />
      <el-table-column prop="category" label="分类" width="130" />
      <el-table-column label="价格" width="130">
        <template #default="{ row }">{{ fmtMoney(row.price) }}</template>
      </el-table-column>
      <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '上架' : '下架' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 商品新建/编辑弹窗：填写名称、分类、价格、描述与上下架状态 -->
    <el-dialog v-model="dialog" :title="form.id ? '编辑商品' : '新建商品'" width="520px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="分类"><el-input v-model="form.category" /></el-form-item>
        <el-form-item label="价格"><el-input-number v-model="form.price" :min="0" :step="100" style="width: 100%" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="上架" :value="1" />
            <el-option label="下架" :value="0" />
          </el-select>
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
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { productApi } from '../api'
import { fmtMoney } from '../utils/options'

// 商品列表数据
const rows = ref([])
// 列表加载状态
const loading = ref(false)
// 是否显示商品新建/编辑弹窗
const dialog = ref(false)
// 保存中状态（审计#29）：防重复提交
const saving = ref(false)
// 商品表单对象（新建/编辑共用，含 id 表示编辑）
const form = reactive({})

// 加载全部商品列表并更新 rows
async function load() {
  loading.value = true
  try {
    rows.value = await productApi.list()
  } finally {
    loading.value = false
  }
}
// 重置商品表单：先填默认值（价格 0、状态上架），再用 src（编辑时为行数据）覆盖
function resetForm(src = {}) {
  Object.assign(form, { id: null, name: '', category: '', price: 0, description: '', status: 1, ...src })
}
// 打开新建商品弹窗
function openCreate() {
  resetForm()
  dialog.value = true
}
// 打开编辑商品弹窗：用行数据填充表单
function openEdit(row) {
  resetForm({ ...row })
  dialog.value = true
}
// 保存商品：组装请求体（分类/描述为空转 null），有 id 走更新、无 id 走新建，成功后关弹窗并刷新列表
async function onSave() {
  if (saving.value) return
  saving.value = true
  try {
  const body = {
    name: form.name, category: form.category || null, price: form.price,
    description: form.description || null, status: form.status
  }
  if (form.id) await productApi.update(form.id, body)
  else await productApi.create(body)
  ElMessage.success('已保存')
  dialog.value = false
  load()
  } finally {
    saving.value = false
  }
}
// 删除商品：先弹确认框（提示被订单引用时应改下架），确认后调用删除接口并刷新列表
async function onDelete(row) {
  await ElMessageBox.confirm(`确定删除商品「${row.name}」吗？若已被订单引用，后端会拒绝删除并提示改为下架。`, '提示', { type: 'warning' })
  await productApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

// 页面挂载后加载商品列表
onMounted(load)
</script>

<style scoped>
.hint { color: #909399; font-size: 13px; }
</style>
