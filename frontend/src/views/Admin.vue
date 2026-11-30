<!-- 系统管理页（仅管理员）：以标签页管理用户、部门，并只读查看角色列表；含新建/编辑用户与部门的弹窗表单 -->
<template>
  <div class="page-card">
    <el-tabs v-model="tab">
      <!-- 用户管理 -->
      <el-tab-pane label="用户管理" name="users">
        <div class="toolbar">
          <span class="spacer" />
          <el-button type="primary" @click="openUserCreate">新建用户</el-button>
        </div>
        <el-table :data="users" v-loading="loading" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="username" label="用户名" width="120" />
          <el-table-column prop="real_name" label="姓名" width="110" />
          <el-table-column label="角色" width="120">
            <template #default="{ row }">{{ roleName(row.role_id) }}</template>
          </el-table-column>
          <el-table-column label="部门" width="130">
            <template #default="{ row }">{{ deptName(row.dept_id) }}</template>
          </el-table-column>
          <el-table-column prop="phone" label="电话" width="130" />
          <el-table-column prop="email" label="邮箱" min-width="170" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '启用' : '禁用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="140">
            <template #default="{ row }">
              <el-button link type="primary" @click="openUserEdit(row)">编辑</el-button>
              <el-button link type="danger" @click="onUserDelete(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- 部门管理 -->
      <el-tab-pane label="部门管理" name="depts">
        <div class="toolbar">
          <span class="spacer" />
          <el-button type="primary" @click="openDeptCreate">新建部门</el-button>
        </div>
        <el-table :data="depts" v-loading="loading" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="name" label="部门名称" min-width="180" />
          <el-table-column label="负责人" width="140">
            <template #default="{ row }">{{ userName(row.manager_id) }}</template>
          </el-table-column>
          <el-table-column prop="parent_id" label="上级部门ID" width="120" />
          <el-table-column label="操作" width="140">
            <template #default="{ row }">
              <el-button link type="primary" @click="openDeptEdit(row)">编辑</el-button>
              <el-button link type="danger" @click="onDeptDelete(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- 角色列表（只读，后端仅提供查询） -->
      <el-tab-pane label="角色列表" name="roles">
        <el-table :data="roles" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="name" label="角色名称" width="160" />
          <el-table-column prop="code" label="代码" width="140" />
          <el-table-column label="权限说明">
            <template #default="{ row }">{{ JSON.stringify(row.permissions_json) }}</template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- 用户新建/编辑弹窗：有 id 时为编辑（用户名不可改、密码留空表示不修改），无 id 时为新建 -->
    <el-dialog v-model="userDialog" :title="userForm.id ? '编辑用户' : '新建用户'" width="540px">
      <el-form :model="userForm" label-width="80px">
        <el-form-item label="用户名" required><el-input v-model="userForm.username" :disabled="!!userForm.id" /></el-form-item>
        <el-form-item label="密码">
          <el-input v-model="userForm.password" type="password" show-password
            :placeholder="userForm.id ? '留空表示不修改' : '请设置初始密码'" />
        </el-form-item>
        <el-form-item label="姓名" required><el-input v-model="userForm.real_name" /></el-form-item>
        <el-form-item label="角色" required>
          <el-select v-model="userForm.role_id" style="width: 100%">
            <el-option v-for="r in roles" :key="r.id" :label="`${r.name}（${r.code}）`" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="部门">
          <el-select v-model="userForm.dept_id" clearable style="width: 100%">
            <el-option v-for="d in depts" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="电话"><el-input v-model="userForm.phone" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="userForm.email" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="userForm.status" style="width: 100%">
            <el-option label="启用" :value="1" />
            <el-option label="禁用" :value="0" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="userDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onUserSave">保存</el-button>
      </template>
    </el-dialog>

    <!-- 部门新建/编辑弹窗：填写部门名称、负责人与上级部门 -->
    <el-dialog v-model="deptDialog" :title="deptForm.id ? '编辑部门' : '新建部门'" width="480px">
      <el-form :model="deptForm" label-width="90px">
        <el-form-item label="部门名称" required><el-input v-model="deptForm.name" /></el-form-item>
        <el-form-item label="负责人">
          <el-select v-model="deptForm.manager_id" clearable style="width: 100%">
            <el-option v-for="u in users" :key="u.id" :label="`${u.real_name}（${u.username}）`" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="上级部门">
          <el-select v-model="deptForm.parent_id" clearable style="width: 100%">
            <el-option v-for="d in depts" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deptDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="onDeptSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminApi } from '../api'

// 当前激活的标签页：users 用户管理 / depts 部门管理 / roles 角色列表
const tab = ref('users')
// 列表加载状态（控制表格 v-loading）
const loading = ref(false)
// 用户列表数据
const users = ref([])
// 部门列表数据
const depts = ref([])
// 角色列表数据
const roles = ref([])
// 保存中状态（审计#29）：用户/部门保存共用，防重复提交
const saving = ref(false)
// 是否显示用户新建/编辑弹窗
const userDialog = ref(false)
// 是否显示部门新建/编辑弹窗
const deptDialog = ref(false)
// 用户表单对象（新建时含默认值，编辑时由行数据填充；含 id 表示编辑）
const userForm = reactive({})
// 部门表单对象（含义同 userForm）
const deptForm = reactive({})

// 根据角色 id 查找角色名称，找不到时返回 #id
function roleName(id) {
  return roles.value.find((r) => r.id === id)?.name || `#${id}`
}
// 根据部门 id 查找部门名称，找不到时返回 '-'
function deptName(id) {
  return depts.value.find((d) => d.id === id)?.name || '-'
}
// 根据用户 id 查找用户姓名，找不到时返回 '-'
function userName(id) {
  return users.value.find((u) => u.id === id)?.real_name || '-'
}

// 并行加载用户、部门、角色三份列表数据，并管理 loading 状态
async function loadAll() {
  loading.value = true
  try {
    ;[users.value, depts.value, roles.value] = await Promise.all([
      adminApi.users(), adminApi.depts(), adminApi.roles()
    ])
  } finally {
    loading.value = false
  }
}

// 打开新建用户弹窗：把 userForm 重置为默认值（默认角色取角色列表第一项、状态启用）
function openUserCreate() {
  Object.assign(userForm, {
    id: null, username: '', password: '', real_name: '', role_id: roles.value[0]?.id,
    dept_id: null, phone: '', email: '', status: 1
  })
  userDialog.value = true
}
// 打开编辑用户弹窗：用行数据填充 userForm，并清空密码字段（留空表示不改密码）
function openUserEdit(row) {
  Object.assign(userForm, { ...row, password: '' })
  userDialog.value = true
}
// 保存用户：组装请求体（空的可选字段转 null、密码非空才带上），有 id 走更新、无 id 走新建，成功后关弹窗并刷新列表
async function onUserSave() {
  if (saving.value) return
  saving.value = true
  try {
  const body = {
    username: userForm.username, real_name: userForm.real_name, role_id: userForm.role_id,
    dept_id: userForm.dept_id || null, phone: userForm.phone || null,
    email: userForm.email || null, status: userForm.status
  }
  if (userForm.password) body.password = userForm.password
  if (userForm.id) await adminApi.updateUser(userForm.id, body)
  else await adminApi.createUser(body)
  ElMessage.success('已保存')
  userDialog.value = false
  loadAll()
  } finally {
    saving.value = false
  }
}
// 删除用户：先弹确认框，确认后调用删除接口并刷新列表
async function onUserDelete(row) {
  await ElMessageBox.confirm(`确定删除用户「${row.username}」吗？`, '提示', { type: 'warning' })
  await adminApi.removeUser(row.id)
  ElMessage.success('已删除')
  loadAll()
}

// 打开新建部门弹窗：把 deptForm 重置为空值
function openDeptCreate() {
  Object.assign(deptForm, { id: null, name: '', manager_id: null, parent_id: null })
  deptDialog.value = true
}
// 打开编辑部门弹窗：用行数据填充 deptForm
function openDeptEdit(row) {
  Object.assign(deptForm, { ...row })
  deptDialog.value = true
}
// 保存部门：组装请求体（负责人/上级部门为空时转 null），有 id 走更新、无 id 走新建，成功后关弹窗并刷新列表
async function onDeptSave() {
  if (saving.value) return
  saving.value = true
  try {
    const body = { name: deptForm.name, manager_id: deptForm.manager_id || null, parent_id: deptForm.parent_id || null }
    if (deptForm.id) await adminApi.updateDept(deptForm.id, body)
    else await adminApi.createDept(body)
    ElMessage.success('已保存')
    deptDialog.value = false
    loadAll()
  } finally {
    saving.value = false
  }
}
// 删除部门：先弹确认框，确认后调用删除接口并刷新列表
async function onDeptDelete(row) {
  await ElMessageBox.confirm(`确定删除部门「${row.name}」吗？`, '提示', { type: 'warning' })
  await adminApi.removeDept(row.id)
  ElMessage.success('已删除')
  loadAll()
}

// 页面挂载后加载全部列表数据
onMounted(loadAll)
</script>
