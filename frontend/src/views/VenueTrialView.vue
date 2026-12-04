<template>
  <section class="page trial-page" data-testid="venue-trial-page" data-module="venue_trial">
    <header class="page-head">
      <div>
        <h2>场所试选</h2>
        <p class="page-desc">
          师傅登记授徒前，按课程名称与开课周期检索本期可办理的传习场所；同名课程按「场所 + 开课周期」
          区分，选定后带到传习所确认课程归班，补办课位由传习所核对原场试选记录并出具报到名单。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="trial-refresh" type="button" @click="reloadAll">刷新数据</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">本期可试选选项</span>
        <strong class="stat-value">{{ selectableCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">场所试选记录</span>
        <strong class="stat-value">{{ trials.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">报到名单</span>
        <strong class="stat-value">{{ rosters.length }}</strong>
      </article>
    </div>

    <form class="filter-bar trial-filter" @submit.prevent="query">
      <label class="filter-item">
        <span>课程名称</span>
        <input
          v-model="filters.course"
          data-testid="trial-filter-course"
          placeholder="如：苏绣技艺"
        />
      </label>
      <label class="filter-item">
        <span>开课周期 / 学习周期</span>
        <input
          v-model="filters.cycle"
          data-testid="trial-filter-cycle"
          placeholder="如：秋班、春班"
        />
      </label>
      <label class="filter-item">
        <span>传习场所</span>
        <input
          v-model="filters.venue"
          data-testid="trial-filter-venue"
          placeholder="如：乙场"
        />
      </label>
      <label class="filter-item checkbox-item">
        <input v-model="currentOnly" type="checkbox" data-testid="trial-filter-current" />
        <span>仅看本期（不显示别期名额）</span>
      </label>
      <button class="btn primary" data-testid="trial-query" type="submit" :disabled="loading">
        {{ loading ? '查询中…' : '查询' }}
      </button>
      <button class="btn ghost" data-testid="trial-reset" type="button" @click="resetFilters">
        重置条件
      </button>
    </form>

    <p v-if="notice" class="trial-notice" :class="notice.type" role="status" data-testid="trial-notice">
      {{ notice.text }}
    </p>

    <div class="table-scroll">
      <table class="data-table trial-table">
        <thead>
          <tr>
            <th>课程名称</th>
            <th>传习场所（稳定编号）</th>
            <th>开课周期</th>
            <th>场所确认</th>
            <th>本期</th>
            <th>公开报名</th>
            <th>补办课位</th>
            <th>试选操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in offerings"
            :key="row.offering_code"
            :data-testid="`trial-offering-row-${row.offering_code}`"
            :data-code="row.offering_code"
            :data-selectable="String(row.selectable)"
            :class="{ 'row-selected': row.offering_code === selectedCode }"
          >
            <td>
              <strong>{{ row.课程名称 }}</strong>
              <div class="muted code-text">{{ row.offering_code }}</div>
            </td>
            <td>
              {{ row.场所名称 }}
              <div class="muted">{{ row.场所全称 || row.venue_code }}</div>
            </td>
            <td>
              {{ row.周期 }}
              <div class="muted">{{ row.期次 }}</div>
            </td>
            <td>
              <span class="badge" :class="row.venue_confirmed ? 'ok' : 'bad'">
                {{ row.venue_confirmed ? '已确认' : '未确认' }}
              </span>
            </td>
            <td>
              <span class="badge" :class="row.current_period ? 'ok' : 'warn'">
                {{ row.current_period ? '本期' : '别期' }}
              </span>
            </td>
            <td>
              <span class="badge" :class="row.public_open ? 'ok' : 'bad'">
                {{ row.公开报名状态 }}<template v-if="row.停收已办结">（停收已办结）</template>
              </span>
              <div v-if="!row.selectable && row.block_reason" class="muted reason-text">
                {{ row.block_reason }}
              </div>
            </td>
            <td>
              <template v-if="row.makeup_total > 0">
                {{ row.makeup_allocated }} / {{ row.makeup_total }} 已确认
                <div class="muted">剩余 {{ row.makeup_remaining }} 席</div>
              </template>
              <span v-else class="muted">无补办席</span>
            </td>
            <td class="row-actions">
              <button
                class="btn"
                :class="{ primary: row.offering_code === selectedCode }"
                type="button"
                :data-testid="`trial-select-${row.offering_code}`"
                :disabled="!row.selectable"
                :title="row.selectable ? '选定该课程-场所-周期选项' : row.block_reason"
                @click="selectOffering(row)"
              >
                {{ row.offering_code === selectedCode ? '✓ 已选定' : '选择此条' }}
              </button>
            </td>
          </tr>
          <tr v-if="!offerings.length">
            <td colspan="8" class="empty-state">没有符合条件的课程选项，请调整课程或周期筛选</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="pager" data-testid="trial-pager">
      <span>共 {{ total }} 条，第 {{ page }} / {{ totalPages || 1 }} 页</span>
      <div class="pager-btns">
        <button class="btn" data-testid="trial-page-prev" type="button" :disabled="page <= 1 || loading" @click="goPage(page - 1)">
          上一页
        </button>
        <button
          v-for="p in pageNumbers"
          :key="p"
          class="btn page-num"
          :class="{ primary: p === page }"
          type="button"
          :data-testid="`trial-page-${p}`"
          @click="goPage(p)"
        >
          {{ p }}
        </button>
        <button class="btn" data-testid="trial-page-next" type="button" :disabled="page >= totalPages || loading" @click="goPage(page + 1)">
          下一页
        </button>
      </div>
    </div>

    <div class="trial-grid">
      <!-- 选中选项：始终按稳定编号锚定，翻页/重查不换同名结果 -->
      <section class="panel selection-panel" data-testid="trial-selection-card">
        <h3>当前选定的试选选项</h3>
        <template v-if="selectedDetail">
          <dl class="identity-list" data-testid="trial-selected-identity">
            <dt>稳定编号</dt><dd data-testid="trial-selected-code">{{ selectedDetail.offering_code }}</dd>
            <dt>课程</dt><dd>{{ selectedDetail.课程名称 }}</dd>
            <dt>传习场所</dt><dd>{{ selectedDetail.场所名称 }}（{{ selectedDetail.venue_code }}）</dd>
            <dt>开课周期</dt><dd>{{ selectedDetail.周期 }} · {{ selectedDetail.期次 }}</dd>
          </dl>
          <div class="validity-line">
            <span class="badge" :class="selectedValidity?.valid ? 'ok' : 'warn'" data-testid="trial-selected-badge">
              {{ selectedValidity?.valid ? '原选项仍有效' : '原选项需核对' }}
            </span>
            <button class="link" data-testid="trial-check-validity" type="button" :disabled="checkingValidity" @click="checkSelectedValidity">
              {{ checkingValidity ? '核对中…' : '查询原选项是否仍有效' }}
            </button>
          </div>
          <div v-if="validityResult" class="validity-box" data-testid="trial-validity-result">
            <p :class="validityResult.valid ? 'ok-text' : 'err-text'">{{ validityResult.message }}</p>
            <ul v-if="validityResult.reasons?.length" class="reason-list">
              <li v-for="reason in validityResult.reasons" :key="reason">{{ reason }}</li>
            </ul>
            <div v-if="validityResult.same_name_alternatives?.length" class="alt-list">
              同名其他结果（不会替换当前选择）：
              <span v-for="alt in validityResult.same_name_alternatives" :key="alt.offering_code" class="alt-chip">
                {{ alt.课程名称 }} · {{ alt.场所名称 }} · {{ alt.周期 }}（{{ alt.offering_code }}）
              </span>
            </div>
          </div>
          <p v-if="!selectedOnCurrentPage" class="muted note-text">
            所选选项不在当前页结果中，仍按稳定编号 {{ selectedCode }} 保留，不会换成同名结果。
          </p>

          <div class="create-form">
            <label class="create-field">
              <span>师傅姓名</span>
              <input v-model="masterName" data-testid="trial-master" placeholder="登记授徒的师傅" />
            </label>
            <label class="create-field">
              <span>徒弟姓名</span>
              <input v-model="apprenticeName" data-testid="trial-apprentice" placeholder="本次试选的学员" />
            </label>
            <button class="btn primary" data-testid="trial-save" type="button" :disabled="saving" @click="saveTrial">
              {{ saving ? '提交中…' : '保存场所试选记录' }}
            </button>
          </div>
        </template>
        <p v-else class="empty-state">请在上方检索结果中选择一条「可试选」的课程-场所-周期选项。</p>
      </section>

      <!-- 已有试选记录 -->
      <section class="panel">
        <h3>场所试选记录（{{ trials.length }}）</h3>
        <div class="table-scroll">
          <table class="data-table compact" data-testid="trial-list">
            <thead>
              <tr><th>试选编号</th><th>课程</th><th>场所</th><th>周期</th><th>师傅/徒弟</th><th>状态</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="t in trials" :key="String(t.id)" :data-testid="`trial-record-${t.id}`">
                <td class="code-text">{{ t.trial_no }}</td>
                <td>{{ t.课程名称 }}</td>
                <td>{{ t.场所名称 }}</td>
                <td>{{ t.周期 }}</td>
                <td>{{ t.师傅姓名 }} / {{ t.徒弟姓名 }}</td>
                <td><span class="badge" :class="trialStatusClass(t.trial_status)">{{ t.trial_status }}</span></td>
                <td class="row-actions">
                  <button
                    v-if="['已试选', '已提交归班'].includes(t.trial_status)"
                    class="link"
                    type="button"
                    :data-testid="`trial-submit-${t.trial_no}`"
                    @click="submitTrial(t)"
                  >提交归班</button>
                  <button class="link" type="button" :data-testid="`trial-check-${t.trial_no}`" @click="checkTrial(t)">
                    核对原选项
                  </button>
                </td>
              </tr>
              <tr v-if="!trials.length"><td colspan="7" class="empty-state">暂无试选记录</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <!-- 传习所：本期补办课位办理 + 报到名单 -->
    <section class="panel makeup-panel" data-testid="makeup-panel">
      <h3>传习所办理本期补办课位与报到名单</h3>
      <p class="page-desc">
        公开停收后，仅保护单位补办课位通道可用。系统按场所试选记录核对能到<strong>原场</strong>、
        原开课周期的学员，并与持召回单等补办申请合并核对；唯一席位在事务内确认，一席不会分给两人。
      </p>
      <div class="makeup-bar">
        <label class="filter-item">
          <span>补办开班条目</span>
          <select v-model="makeupCode" data-testid="makeup-offering">
            <option v-for="o in allOfferings" :key="o.offering_code" :value="o.offering_code">
              {{ o.课程名称 }} · {{ o.场所名称 }} · {{ o.周期 }}（{{ o.期次 }}）
            </option>
          </select>
        </label>
        <button class="btn" data-testid="makeup-check" type="button" :disabled="loadingCandidates" @click="loadCandidates()">
          {{ loadingCandidates ? '核对中…' : '按原场+周期核对补办资格' }}
        </button>
        <label class="filter-item">
          <span>确认归班的学员</span>
          <select v-model="admitRef" data-testid="makeup-admit-select">
            <option value="">（仅编制名单，不确认席位）</option>
            <option v-for="c in admitCandidates" :key="`${c.ref_type}-${c.ref_no}`" :value="c.ref_no">
              {{ c.name }}（{{ c.ref_type === 'trial' ? '试选记录' : '补办申请' }} {{ c.ref_no }}
              <template v-if="c.evidence_no"> / {{ c.evidence_type }} {{ c.evidence_no }}</template>）
            </option>
          </select>
        </label>
        <button class="btn primary" data-testid="makeup-roster" type="button" :disabled="rosterSaving" @click="generateRoster(true)">
          {{ rosterSaving ? '办理中…' : '办理补办课位并出具报到名单' }}
        </button>
        <button class="btn ghost" data-testid="makeup-draft" type="button" :disabled="rosterSaving" @click="generateRoster(false)">
          仅编制待确认名单
        </button>
      </div>

      <div v-if="candidates" class="candidate-box" data-testid="makeup-candidates">
        <p class="seat-line">
          席位：补办 {{ candidates.seat.makeup_total }} 席，已确认 {{ candidates.seat.makeup_allocated }}，
          剩余 {{ candidates.seat.makeup_remaining }}。{{ candidates.message }}
        </p>
        <div class="table-scroll">
          <table class="data-table compact">
            <thead>
              <tr><th>学员</th><th>来源</th><th>凭证</th><th>原场/周期</th><th>能到原场</th><th>资格/状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in candidates.trial_candidates" :key="`t-${c.ref_no}`" :data-testid="`makeup-candidate-${c.name}`">
                <td>{{ c.name }}（师傅：{{ c.master || '—' }}）</td>
                <td>场所试选 {{ c.ref_no }}</td>
                <td>{{ c.资格 || '有效试选' }}</td>
                <td>{{ c.venue }} · {{ c.cycle }}</td>
                <td><span class="badge ok">是</span></td>
                <td><span class="badge" :class="c.eligible ? 'ok' : 'bad'">{{ c.trial_status }}</span></td>
              </tr>
              <tr v-for="a in candidates.application_candidates" :key="`a-${a.ref_no}`" :data-testid="`makeup-application-${a.name}`">
                <td>{{ a.name }}（{{ a.identity }}）</td>
                <td>补办申请 {{ a.ref_no }}</td>
                <td>{{ a.evidence_type }}：{{ a.evidence_no }}</td>
                <td>{{ candidates.offering.场所名称 }} · {{ candidates.offering.周期 }}</td>
                <td><span class="badge" :class="a.able_to_attend_original_venue ? 'ok' : 'bad'">
                  {{ a.able_to_attend_original_venue ? '是' : '否' }}
                </span></td>
                <td><span class="badge warn">{{ a.application_status }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-if="rosterNotice" class="trial-notice" :class="rosterNotice.type" data-testid="makeup-result">
        {{ rosterNotice.text }}
      </p>

      <div class="roster-list" data-testid="roster-list">
        <article v-for="r in rosters" :key="r.roster_no" class="roster-card" :data-testid="`roster-card-${r.roster_no}`">
          <div class="roster-head">
            <div>
              <strong>{{ r.roster_no }}</strong>
              <span class="badge" :class="r.status === '已出具' ? 'ok' : 'warn'">{{ r.status }}</span>
              <span class="muted">{{ r.课程名称 }} · {{ r.场所名称 }} · {{ r.周期 }} · {{ r.期次 }}</span>
            </div>
            <button class="btn primary" type="button" :data-testid="`goto-training-${r.roster_no}`" @click="goTraining(r)">
              前往授徒工作台登记
            </button>
          </div>
          <div class="table-scroll">
            <table class="data-table compact">
              <thead>
                <tr><th>报到学员</th><th>来源凭证</th><th>到场核对</th><th>席位确认</th><th>报到状态</th></tr>
              </thead>
              <tbody>
                <tr v-for="m in r.members" :key="`${m.ref_no}-${m.name}`">
                  <td>{{ m.name }}</td>
                  <td>{{ m.凭证类型 }} {{ m.凭证编号 }}（{{ m.ref_no }}）</td>
                  <td>{{ m.到场确认 }}</td>
                  <td>
                    <span class="badge" :class="m.归班确认 === '已确认' ? 'ok' : 'warn'">
                      {{ m.归班确认 }}<template v-if="m.席位"> · {{ m.席位 }}</template>
                    </span>
                  </td>
                  <td>{{ m.报到状态 }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </article>
        <p v-if="!rosters.length" class="empty-state">尚未出具报到名单；办理补办课位后将在此展示。</p>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  createTrial,
  fetchMakeupCandidates,
  generateRoster as apiGenerateRoster,
  getOffering,
  getOfferingValidity,
  getTrialValidity,
  listRosters,
  listTrials,
  runTrialAction,
  searchOfferings,
  type MakeupCandidate,
  type MakeupCandidates,
  type Offering,
  type Roster,
  type TrialRecord,
  type ValidityResult,
} from '@/api/venue-trial'

const router = useRouter()
const SELECTED_STORAGE_KEY = 'venue-trial-selected-code'
const PAGE_SIZE = 10

const filters = ref({ course: '苏绣技艺', cycle: '', venue: '' })
const currentOnly = ref(true)
const page = ref(1)
const offerings = ref<Offering[]>([])
const total = ref(0)
const loading = ref(false)
let requestNumber = 0

const allOfferings = ref<Offering[]>([])
const trials = ref<TrialRecord[]>([])
const rosters = ref<Roster[]>([])

const selectedCode = ref('')
const selectedDetail = ref<Offering | null>(null)
const selectedValidity = ref<ValidityResult | null>(null)
const validityResult = ref<ValidityResult | null>(null)
const checkingValidity = ref(false)

const masterName = ref('陈师傅')
const apprenticeName = ref('小林')
const saving = ref(false)

const makeupCode = ref('OFR-SX-YI-AUT26')
const candidates = ref<MakeupCandidates | null>(null)
const loadingCandidates = ref(false)
const admitRef = ref('SX-2026-0901')
const rosterSaving = ref(false)

const notice = ref<{ type: 'ok' | 'err'; text: string } | null>(null)
const rosterNotice = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const pageNumbers = computed(() => {
  const pages: number[] = []
  const start = Math.max(1, Math.min(page.value - 2, totalPages.value - 4))
  for (let p = start; p <= Math.min(totalPages.value, start + 4); p++) pages.push(p)
  return pages
})
const selectableCount = computed(() => allOfferings.value.filter((o) => o.selectable).length)
const selectedOnCurrentPage = computed(() => offerings.value.some((o) => o.offering_code === selectedCode.value))
const admitCandidates = computed<MakeupCandidate[]>(() => {
  if (!candidates.value) return []
  return [...candidates.value.trial_candidates, ...candidates.value.application_candidates].filter(
    (c) => c.eligible,
  )
})

function flash(type: 'ok' | 'err', text: string) {
  notice.value = { type, text }
}

async function loadResults() {
  const current = ++requestNumber
  loading.value = true
  try {
    const result = await searchOfferings(
      {
        course: filters.value.course,
        cycle: filters.value.cycle,
        venue: filters.value.venue,
        currentOnly: currentOnly.value,
      },
      page.value,
      PAGE_SIZE,
    )
    if (current !== requestNumber) return
    offerings.value = result.items
    total.value = result.total
    if (selectedCode.value) await refreshSelectedDetail()
  } catch (error) {
    if (current === requestNumber) {
      flash('err', error instanceof Error ? error.message : '课程选项检索失败')
    }
  } finally {
    if (current === requestNumber) loading.value = false
  }
}

async function loadAllOfferings() {
  try {
    const result = await searchOfferings({}, 1, 200)
    allOfferings.value = result.items
    if (!makeupCode.value && result.items.length) makeupCode.value = result.items[0].offering_code
  } catch {
    // 筛选区数据失败不阻塞主流程
  }
}

async function loadTrials() {
  try {
    const result = await listTrials({})
    trials.value = result.items
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '试选记录读取失败')
  }
}

async function loadRosters() {
  try {
    const result = await listRosters()
    rosters.value = result.items
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '报到名单读取失败')
  }
}

async function loadCandidates(clearNotice = true) {
  loadingCandidates.value = true
  // 手动核对资格时清掉旧的办理回执；办理名单后的静默刷新不能清掉刚出现的结果通知
  if (clearNotice) rosterNotice.value = null
  try {
    candidates.value = await fetchMakeupCandidates({ offering_code: makeupCode.value })
  } catch (error) {
    rosterNotice.value = { type: 'err', text: error instanceof Error ? error.message : '补办资格核对失败' }
  } finally {
    loadingCandidates.value = false
  }
}

async function refreshSelectedDetail() {
  if (!selectedCode.value) return
  try {
    selectedDetail.value = await getOffering(selectedCode.value)
    const v = await getOfferingValidity(selectedCode.value)
    selectedValidity.value = {
      valid: v.valid,
      message: v.block_reason || (v.selectable ? '该选项当前可试选' : '该选项当前不可试选'),
      reasons: v.block_reason ? [v.block_reason] : [],
      offering_code: v.offering_code,
      selectable: v.selectable,
      block_reason: v.block_reason,
    }
  } catch {
    selectedDetail.value = null
  }
}

function selectOffering(row: Offering) {
  selectedCode.value = row.offering_code
  selectedDetail.value = row
  validityResult.value = null
  selectedValidity.value = null
  localStorage.setItem(SELECTED_STORAGE_KEY, row.offering_code)
  void refreshSelectedDetail()
}

async function checkSelectedValidity() {
  if (!selectedCode.value) return
  checkingValidity.value = true
  try {
    const linkedTrial = trials.value.find(
      (t) => t.offering_code === selectedCode.value && t.徒弟姓名 === apprenticeName.value,
    )
    if (linkedTrial) {
      validityResult.value = await getTrialValidity(linkedTrial.trial_no)
    } else {
      const v = await getOfferingValidity(selectedCode.value)
      const offering = v.offering
      const message = v.block_reason
        ? `原选项 ${v.offering_code} 已不可选：${v.block_reason}`
        : v.valid
          ? `原选项 ${v.offering_code} 仍有效：${offering?.课程名称 ?? ''}在${offering?.场所名称 ?? ''}的${offering?.周期 ?? ''}为本期已确认开放选项`
          : `原选项 ${v.offering_code} 当前不可选，请按稳定编号重新核对`
      validityResult.value = {
        valid: v.valid,
        message,
        reasons: v.block_reason ? [v.block_reason] : [],
        current_offering: v.offering,
        offering_code: v.offering_code,
        selectable: v.selectable,
        block_reason: v.block_reason,
      }
    }
    selectedValidity.value = validityResult.value
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '有效性核对失败')
  } finally {
    checkingValidity.value = false
  }
}

async function checkTrial(t: TrialRecord) {
  selectedCode.value = t.offering_code
  apprenticeName.value = t.徒弟姓名
  masterName.value = t.师傅姓名
  localStorage.setItem(SELECTED_STORAGE_KEY, t.offering_code)
  try {
    selectedDetail.value = await getOffering(t.offering_code)
  } catch {
    selectedDetail.value = null
  }
  try {
    validityResult.value = await getTrialValidity(t.trial_no)
    selectedValidity.value = validityResult.value
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '原选项核对失败')
  }
}

async function saveTrial() {
  if (!selectedCode.value) {
    flash('err', '请先在检索结果中选定一条课程选项')
    return
  }
  if (!masterName.value.trim() || !apprenticeName.value.trim()) {
    flash('err', '请填写师傅姓名和徒弟姓名')
    return
  }
  saving.value = true
  notice.value = null
  try {
    const receipt = await createTrial({
      师傅姓名: masterName.value.trim(),
      徒弟姓名: apprenticeName.value.trim(),
      offering_code: selectedCode.value,
    })
    if (!receipt.ok) throw new Error(receipt.message)
    flash('ok', `${receipt.message}（${receipt.entry?.trial_no ?? ''}）`)
    await loadTrials()
    const trialNo = receipt.entry?.trial_no
    if (trialNo) {
      validityResult.value = await getTrialValidity(trialNo)
      selectedValidity.value = validityResult.value
    }
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '试选记录保存失败')
  } finally {
    saving.value = false
  }
}

async function submitTrial(t: TrialRecord) {
  try {
    const receipt = await runTrialAction(t.trial_no, '提交归班')
    if (!receipt.ok) throw new Error(receipt.message)
    flash('ok', receipt.message)
    await loadTrials()
    await checkTrial(t)
  } catch (error) {
    flash('err', error instanceof Error ? error.message : '提交归班失败')
  }
}

async function generateRoster(withAdmit: boolean) {
  if (!makeupCode.value) {
    rosterNotice.value = { type: 'err', text: '请先选择补办开班条目' }
    return
  }
  rosterSaving.value = true
  rosterNotice.value = null
  try {
    const receipt = await apiGenerateRoster({
      offering_code: makeupCode.value,
      operator: '乙场传习所',
      admit_ref: withAdmit && admitRef.value ? admitRef.value : undefined,
    })
    if (!receipt.ok) throw new Error(receipt.message)
    rosterNotice.value = { type: 'ok', text: receipt.message }
    await Promise.all([loadCandidates(false), loadRosters(), loadTrials(), loadAllOfferings(), loadResults()])
  } catch (error) {
    rosterNotice.value = { type: 'err', text: error instanceof Error ? error.message : '报到名单办理失败' }
  } finally {
    rosterSaving.value = false
  }
}

function goTraining(r: Roster) {
  const admitted = r.members.find((m) => m.allocated && m.归班确认 === '已确认') || r.members[0]
  const query: Record<string, string> = { roster: r.roster_no }
  if (admitted?.ref_type === 'trial' && admitted.ref_no) query.trial = admitted.ref_no
  void router.push({ path: '/training', query })
}

function query() {
  page.value = 1
  void loadResults()
}

function goPage(p: number) {
  if (p < 1 || p > totalPages.value || p === page.value) return
  page.value = p
  void loadResults()
}

function resetFilters() {
  filters.value = { course: '', cycle: '', venue: '' }
  currentOnly.value = true
  page.value = 1
  void loadResults()
}

async function reloadAll() {
  await Promise.all([loadResults(), loadAllOfferings(), loadTrials(), loadRosters(), loadCandidates()])
}

function trialStatusClass(status: string): 'ok' | 'warn' | 'bad' {
  if (status === '归班已确认') return 'ok'
  if (status === '待重选' || status === '归班校验失败') return 'bad'
  return 'warn'
}

onMounted(async () => {
  const restored = localStorage.getItem(SELECTED_STORAGE_KEY)
  await Promise.all([loadResults(), loadAllOfferings(), loadTrials(), loadRosters()])
  if (restored) {
    selectedCode.value = restored
    await refreshSelectedDetail()
  }
  await loadCandidates()
})
</script>

<style scoped>
.trial-grid {
  display: grid;
  grid-template-columns: minmax(320px, 1fr) minmax(420px, 1.4fr);
  gap: 14px;
  margin: 16px 0;
}
.panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
  min-width: 0;
}
.panel h3 {
  margin: 0 0 12px;
  font-size: 16px;
}
.trial-filter .checkbox-item {
  flex-direction: row;
  align-items: center;
  gap: 6px;
  padding-bottom: 8px;
}
.checkbox-item input {
  width: auto;
  min-height: 0;
}
.muted {
  color: var(--muted);
  font-size: 12px;
}
.code-text {
  font-family: 'IBM Plex Mono', ui-monospace, monospace;
  font-size: 12px;
  color: var(--muted);
}
.reason-text {
  max-width: 260px;
  line-height: 1.5;
  margin-top: 4px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge.ok { background: #e7f4ec; color: #176b3a; border-color: #bfe3cd; }
.badge.warn { background: #fdf3e2; color: #8a5a12; border-color: #f0d9ac; }
.badge.bad { background: #fdeceb; color: #b42318; border-color: #f3c4c0; }
.row-selected {
  background: #eef6f0;
  box-shadow: inset 3px 0 0 var(--brand);
}
.pager {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin: 10px 0 4px;
  font-size: 13px;
  color: var(--muted);
  flex-wrap: wrap;
}
.pager-btns { display: flex; gap: 6px; flex-wrap: wrap; }
.page-num { min-width: 38px; padding: 6px 10px; }
.trial-notice {
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  margin: 10px 0;
}
.trial-notice.ok { background: #e7f4ec; color: #176b3a; border: 1px solid #bfe3cd; }
.trial-notice.err { background: #fdeceb; color: #b42318; border: 1px solid #f3c4c0; }
.identity-list {
  display: grid;
  grid-template-columns: 92px 1fr;
  gap: 6px 10px;
  margin: 0 0 10px;
  font-size: 13px;
}
.identity-list dt { color: var(--muted); }
.identity-list dd { margin: 0; font-weight: 600; word-break: break-all; }
.validity-line {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.validity-box {
  background: #f6f9f7;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  margin-bottom: 10px;
}
.ok-text { color: #176b3a; margin: 0 0 6px; }
.err-text { color: #b42318; margin: 0 0 6px; }
.reason-list { margin: 0 0 6px; padding-left: 18px; }
.alt-list { color: var(--muted); line-height: 1.9; }
.alt-chip {
  display: inline-block;
  margin: 2px 4px 0 0;
  padding: 1px 8px;
  border: 1px dashed var(--border);
  border-radius: 999px;
  background: #fff;
  font-size: 12px;
}
.note-text { margin: 6px 0; }
.create-form {
  margin-top: 12px;
  border-top: 1px dashed var(--border);
  padding-top: 12px;
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 10px;
  align-items: end;
}
.create-form .create-field { margin: 0; }
.create-form .btn { min-height: 40px; }
.compact th, .compact td { padding: 8px; font-size: 12.5px; }
.makeup-panel { margin-bottom: 24px; }
.makeup-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-end;
  background: #f6f9f7;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 12px;
}
.makeup-bar .filter-item { min-width: 200px; flex: 1 1 220px; }
.makeup-bar select {
  width: 100%;
  font: inherit;
  padding: 8px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  background: #fff;
}
.candidate-box { margin-bottom: 12px; }
.seat-line { font-size: 13px; margin: 0 0 10px; line-height: 1.7; }
.roster-list { display: flex; flex-direction: column; gap: 12px; margin-top: 14px; }
.roster-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  background: #fbfdfc;
}
.roster-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.roster-head > div { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
@media (max-width: 1100px) {
  .trial-grid { grid-template-columns: 1fr; }
  .create-form { grid-template-columns: 1fr; }
}
</style>
