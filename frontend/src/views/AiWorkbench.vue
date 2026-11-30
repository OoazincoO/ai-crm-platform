<!-- AI 工作台页：以标签页提供客户画像、话术生成、潜力识别、周报生成、智能推荐五项 AI 功能，结果的 source 字段区分真实大模型与规则模拟降级 -->
<template>
  <div class="page-card">
    <!-- 顶部说明：提示如何从 source 字段辨别 AI 结果来源 -->
    <el-alert type="info" :closable="false" class="src-alert"
      title="AI 结果来源看每条结果的 source 字段：llm = 真实大模型生成；rule-mock = 无 Key/调用失败时的规则模拟降级。后端配置 LLM_API_KEY 后自动切换，页面无需改动。" />
    <el-tabs v-model="tab">
      <!-- 客户画像 -->
      <el-tab-pane label="客户画像" name="profile">
        <div class="toolbar">
          <CustomerPicker v-model="profileCustomer" />
          <el-button type="primary" :loading="busy.profile" @click="runProfile">{{ busy.profile ? '大模型生成中，请稍候…' : '生成画像' }}</el-button>
        </div>
        <div v-if="profile" class="result">
          <p><b>客户：</b>{{ profile.customer_name }}
            <el-tag :type="profile.value_level === '高' ? 'danger' : profile.value_level === '中' ? 'warning' : 'info'">
              价值等级：{{ profile.value_level }}
            </el-tag>
            <SourceBadge :source="profile.source" />
          </p>
          <p><b>画像标签：</b>
            <el-tag v-for="t in profile.tags" :key="t" style="margin-right: 4px">{{ t }}</el-tag>
          </p>
          <el-descriptions :column="3" border>
            <el-descriptions-item label="累计消费">{{ fmtMoney(profile.total_spend) }}</el-descriptions-item>
            <el-descriptions-item label="订单数">{{ profile.order_count }}</el-descriptions-item>
            <el-descriptions-item label="跟进次数">{{ profile.follow_count }}</el-descriptions-item>
          </el-descriptions>
          <p class="basis"><b>判定依据：</b>{{ profile.basis }}</p>
        </div>
        <el-empty v-else description="选择客户后点击生成" :image-size="60" />
      </el-tab-pane>

      <!-- 话术生成 -->
      <el-tab-pane label="话术生成" name="script">
        <el-form :inline="true" :model="scriptForm">
          <el-form-item label="客户（可选）"><CustomerPicker v-model="scriptForm.customer_id" clearable /></el-form-item>
          <el-form-item label="场景">
            <el-select v-model="scriptForm.scene" style="width: 150px">
              <el-option v-for="s in SCENES" :key="s" :label="s" :value="s" />
            </el-select>
          </el-form-item>
          <el-form-item label="客户诉求">
            <el-input v-model="scriptForm.demand" placeholder="如：想降低获客成本" style="width: 240px" />
          </el-form-item>
          <el-form-item><el-button type="primary" :loading="busy.script" @click="runScript">{{ busy.script ? '大模型生成中，请稍候…' : '生成话术' }}</el-button></el-form-item>
        </el-form>
        <div v-if="script" class="result">
          <div class="block-title">跟进话术<SourceBadge :source="script.source" /></div>
          <el-input :model-value="script.talk_script" type="textarea" :rows="4" readonly />
          <div class="block-title">邮件模板</div>
          <el-input v-for="(m, i) in script.email_templates" :key="i" :model-value="m" type="textarea"
            :rows="5" readonly class="mail" />
          <!-- 结果动作（审计#21）：生成结果不再是断头路，可复制、可沉淀为跟进记录 -->
          <div class="result-actions">
            <el-button size="small" @click="copyText(script.talk_script, '话术')">复制话术</el-button>
            <el-button size="small" @click="copyText([script.talk_script, ...script.email_templates].join('\n\n'), '话术与邮件')">复制话术+邮件</el-button>
            <el-button v-if="scriptForm.customer_id" size="small" type="primary" @click="saveScriptAsFollow">存为该客户跟进记录</el-button>
          </div>
        </div>
        <el-empty v-else description="填写场景与诉求后点击生成" :image-size="60" />
      </el-tab-pane>

      <!-- 潜力识别 -->
      <el-tab-pane label="潜力识别" name="potential">
        <div class="toolbar">
          <CustomerPicker v-model="potentialCustomer" />
          <el-button type="primary" :loading="busy.potential" @click="runPotential">{{ busy.potential ? '大模型生成中，请稍候…' : '识别潜力' }}</el-button>
        </div>
        <div v-if="potential" class="result">
          <el-row :gutter="16" align="middle">
            <el-col :span="7">
              <el-progress type="dashboard" :percentage="potential.potential_score"
                :color="potential.is_high_potential ? '#f56c6c' : '#1677ff'" :width="150">
                <template #default="{ percentage }">
                  <div class="score">{{ percentage }} 分</div>
                  <div class="score-sub">潜力评分</div>
                </template>
              </el-progress>
            </el-col>
            <el-col :span="17">
              <p>
                <el-tag v-if="potential.is_high_potential" type="danger" size="large">高潜力客户，优先跟进</el-tag>
                <el-tag v-else type="info" size="large">普通潜力</el-tag>
                <SourceBadge :source="potential.source" />
              </p>
              <el-descriptions :column="2" border>
                <el-descriptions-item label="距上次跟进">{{ potential.days_since_last_follow >= 999 ? '从未跟进' : potential.days_since_last_follow + ' 天' }}</el-descriptions-item>
                <el-descriptions-item label="在途商机">{{ potential.open_opportunities }} 个</el-descriptions-item>
              </el-descriptions>
              <p class="basis"><b>跟进建议：</b>{{ potential.suggestion }}</p>
            </el-col>
          </el-row>
        </div>
        <el-empty v-else description="选择客户后点击识别" :image-size="60" />
      </el-tab-pane>

      <!-- 周报生成 -->
      <el-tab-pane label="周报生成" name="weekly">
        <div class="toolbar">
          <el-select v-if="users.length" v-model="weeklyUserId" clearable placeholder="默认生成本人周报" style="width: 220px">
            <el-option v-for="u in users" :key="u.id" :label="`${u.real_name}（${u.username}）`" :value="u.id" />
          </el-select>
          <span v-else class="hint">生成当前登录用户的本周周报</span>
          <el-button type="primary" :loading="busy.weekly" @click="runWeekly">{{ busy.weekly ? '大模型生成中，请稍候…' : '生成周报' }}</el-button>
        </div>
        <div v-if="weekly" class="result">
          <h3>{{ weekly.real_name }} 的周报 · {{ weekly.period }}<SourceBadge :source="weekly.source" /></h3>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="本周完成">{{ weekly.completed }}</el-descriptions-item>
            <el-descriptions-item label="业务进展">{{ weekly.progress }}</el-descriptions-item>
            <el-descriptions-item label="存在问题">{{ weekly.problems }}</el-descriptions-item>
            <el-descriptions-item label="下周计划">{{ weekly.next_plan }}</el-descriptions-item>
          </el-descriptions>
          <!-- 周报一键复制（审计#21） -->
          <div class="result-actions">
            <el-button size="small" @click="copyText(weeklyText(), '周报')">复制周报</el-button>
          </div>
        </div>
        <el-empty v-else description="点击生成本周周报" :image-size="60" />
      </el-tab-pane>

      <!-- 智能推荐 -->
      <el-tab-pane label="智能推荐" name="recommend">
        <div class="toolbar">
          <CustomerPicker v-model="recommendCustomer" />
          <el-input-number v-model="topN" :min="1" :max="10" />
          <el-button type="primary" :loading="busy.recommend" @click="runRecommend">{{ busy.recommend ? '大模型生成中，请稍候…' : '生成推荐' }}</el-button>
        </div>
        <div v-if="recommend" class="result" style="margin-bottom: 4px">
          推荐结果<SourceBadge :source="recommend.source" />
        </div>
        <el-row v-if="recommend" :gutter="16">
          <el-col :span="8" v-for="(r, i) in recommend.recommendations" :key="r.product_id">
            <el-card shadow="hover" class="rec-card">
              <div class="rec-rank">推荐 {{ i + 1 }}</div>
              <div class="rec-name">{{ r.name }}</div>
              <div class="rec-price">{{ fmtMoney(r.price) }}</div>
              <div class="rec-reason">{{ r.reason }}</div>
              <!-- 推荐一键建商机（审计#21）：带客户与建议标题跳商机页预填 -->
              <el-button size="small" type="primary" plain style="margin-top: 8px"
                @click="createOppFromRec(r)">新建商机</el-button>
            </el-card>
          </el-col>
        </el-row>
        <el-empty v-else description="选择客户后点击生成推荐" :image-size="60" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { defineComponent, h, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElSelect, ElOption, ElTag } from 'element-plus'
import { aiApi, customerApi } from '../api'
import { fmtMoney, useCustomerOptions, useDeptMemberOptions } from '../utils/options'

// 当前路由：用于读取从客户详情页带过来的 customer_id 查询参数
const route = useRoute()
// 路由实例：推荐卡「新建商机」跳转预填（审计#21）
const router = useRouter()
// 客户下拉数据与远程搜索方法（供下方 CustomerPicker 渲染选项，审计#30）
const { customers, customerLoading, searchCustomers, loadCustomers, ensureCustomer } = useCustomerOptions()
// 周报选人下拉（审计#23）：走本部门成员名单接口，manager 也能拿到本部门名单
const { members: users, loadMembers: loadUsers } = useDeptMemberOptions()

// 客户下拉（内联小组件，避免重复代码）
const CustomerPicker = defineComponent({
  props: { modelValue: { type: Number, default: null }, clearable: Boolean },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () => h(ElSelect, {
      modelValue: props.modelValue,
      clearable: props.clearable,
      filterable: true,
      remote: true, // 远程搜索（审计#30）：输入关键词调列表接口，不再受前 100 条限制
      remoteMethod: searchCustomers,
      loading: customerLoading.value,
      placeholder: '输入姓名/公司搜索客户',
      style: 'width: 240px',
      'onUpdate:modelValue': (v) => emit('update:modelValue', v)
    }, () => customers.value.map((c) =>
      h(ElOption, { key: c.id, label: `${c.name}（${c.company || ''}）`, value: c.id })))
  }
})

// 结果来源徽标（审计#20）：后端结果带 source——llm 绿色「真实大模型」、rule-mock 灰色「规则模拟」，五个结果区共用
const SourceBadge = defineComponent({
  props: { source: { type: String, default: '' } },
  setup(props) {
    return () => props.source
      ? h(ElTag, {
          type: props.source === 'llm' ? 'success' : 'info',
          size: 'small', style: 'margin-left: 8px; vertical-align: middle'
        }, () => (props.source === 'llm' ? '真实大模型' : '规则模拟'))
      : null
  }
})

// 话术生成的可选场景枚举
const SCENES = ['首次跟进', '需求确认', '方案报价', '合同签订', '售后回访', '续费提醒']
// 当前激活的标签页：profile 画像 / script 话术 / potential 潜力 / weekly 周报 / recommend 推荐
const tab = ref('profile')
// 五项功能各自的请求中状态（控制对应按钮的 loading）
const busy = reactive({ profile: false, script: false, potential: false, weekly: false, recommend: false })

// 客户画像：选中的客户 id
const profileCustomer = ref(null)
// 客户画像：接口返回的画像结果（未生成时为 null）
const profile = ref(null)
// 话术生成表单：customer_id 可选客户、scene 场景、demand 客户诉求
const scriptForm = reactive({ customer_id: null, scene: '首次跟进', demand: '' })
// 话术生成结果：含 talk_script 话术与 email_templates 邮件模板数组
const script = ref(null)
// 潜力识别：选中的客户 id
const potentialCustomer = ref(null)
// 潜力识别结果：含潜力评分、是否高潜力、跟进建议等
const potential = ref(null)
// 周报生成：指定的目标用户 id（为空时生成本人周报）
const weeklyUserId = ref(null)
// 周报生成结果
const weekly = ref(null)
// 智能推荐：选中的客户 id
const recommendCustomer = ref(null)
// 智能推荐：期望推荐的商品数量（1~10）
const topN = ref(3)
// 智能推荐结果：含 recommendations 推荐列表
const recommend = ref(null)

// 生成客户画像：未选客户直接返回；请求期间置 busy.profile，完成后保存结果
async function runProfile() {
  if (!profileCustomer.value) return
  busy.profile = true
  try { profile.value = await aiApi.profile(profileCustomer.value) } finally { busy.profile = false }
}
// 生成话术：把表单（客户可为空）提交到话术接口，保存返回的话术与邮件模板
async function runScript() {
  busy.script = true
  try {
    script.value = await aiApi.script({
      customer_id: scriptForm.customer_id || null, scene: scriptForm.scene, demand: scriptForm.demand
    })
  } finally { busy.script = false }
}
// 识别客户潜力：未选客户直接返回；请求后保存潜力评分结果
async function runPotential() {
  if (!potentialCustomer.value) return
  busy.potential = true
  try { potential.value = await aiApi.potential(potentialCustomer.value) } finally { busy.potential = false }
}
// 生成周报：按 weeklyUserId（为空则本人）调用周报接口并保存结果
async function runWeekly() {
  busy.weekly = true
  try { weekly.value = await aiApi.weeklyReport(weeklyUserId.value) } finally { busy.weekly = false }
}
// 复制文本到剪贴板（审计#21）：优先 Clipboard API，非安全上下文时退回 textarea+execCommand
async function copyText(text, label) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      const ta = document.createElement('textarea')
      ta.value = text
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    ElMessage.success(`${label}已复制`)
  } catch {
    ElMessage.error('复制失败，请手动选中文本复制')
  }
}
// 把生成的话术存为该客户的一条跟进记录（审计#21）：让 AI 结果沉淀进业务流
async function saveScriptAsFollow() {
  if (!scriptForm.customer_id || !script.value) return
  await customerApi.addFollow(scriptForm.customer_id, {
    content: `【AI话术·${scriptForm.scene}】${script.value.talk_script}`, next_time: null
  })
  ElMessage.success('已存为该客户的跟进记录，可在客户详情查看')
}
// 把周报四段拼成可直接粘贴的纯文本（审计#21）
function weeklyText() {
  const w = weekly.value
  return `${w.real_name} 的周报 · ${w.period}\n本周完成：${w.completed}\n业务进展：${w.progress}\n存在问题：${w.problems}\n下周计划：${w.next_plan}`
}
// 推荐卡一键建商机（审计#21）：带客户 id 与建议标题跳商机页，弹窗预填（审计#3 的 query 预填机制）
function createOppFromRec(r) {
  router.push({
    path: '/opportunities',
    query: { customer_id: recommendCustomer.value, title: `${r.name} 采购跟进` }
  })
}

// 生成智能推荐：未选客户直接返回；按选中客户与 topN 请求推荐列表并保存
async function runRecommend() {
  if (!recommendCustomer.value) return
  busy.recommend = true
  try { recommend.value = await aiApi.recommend(recommendCustomer.value, topN.value) } finally { busy.recommend = false }
}

// 页面挂载：加载客户/成员下拉；若路由带 customer_id 参数，则预填到画像、潜力、推荐与话术四处
onMounted(() => {
  loadCustomers()
  loadUsers()
  const cid = Number(route.query.customer_id)
  if (cid) {
    profileCustomer.value = cid
    potentialCustomer.value = cid
    recommendCustomer.value = cid
    scriptForm.customer_id = cid
    ensureCustomer(cid) // 远程搜索模式下把预填客户并入选项，保证下拉回显姓名（审计#30）
  }
})
</script>

<style scoped>
.src-alert { margin-bottom: 12px; }
.result { margin-top: 8px; }
.basis { color: #606266; margin-top: 12px; }
.block-title { font-weight: 600; margin: 14px 0 8px; }
.mail { margin-bottom: 10px; }
.score { font-size: 26px; font-weight: 700; }
.score-sub { color: #909399; font-size: 12px; margin-top: 4px; }
.rec-card { margin-bottom: 12px; }
.rec-rank { color: #fa8c16; font-size: 13px; }
.rec-name { font-size: 17px; font-weight: 600; margin: 6px 0; }
.rec-price { color: #1677ff; font-size: 16px; margin-bottom: 6px; }
.rec-reason { color: #606266; font-size: 13px; line-height: 1.6; }
.hint { color: #909399; font-size: 13px; }
.result-actions { margin-top: 10px; display: flex; gap: 8px; }
</style>
