<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="searchFilters">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>

      <template v-if="meta.key === 'instrument'">
        <label class="filter-item">
          <span>校准月份</span>
          <input v-model="history.month" type="month" data-testid="filter-校准月份" />
        </label>
        <label class="filter-item">
          <span>校准日期起</span>
          <input v-model="history.date_from" type="date" data-testid="filter-校准日期-from" />
        </label>
        <label class="filter-item">
          <span>校准日期止</span>
          <input v-model="history.date_to" type="date" data-testid="filter-校准日期-to" />
        </label>
      </template>

      <button class="btn primary" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div v-if="meta.key === 'instrument'" class="month-chips" role="group" aria-label="按校准月份快捷筛选">
      <button
        v-for="month in 12"
        :key="month"
        type="button"
        class="btn month-chip"
        :class="{ active: instrumentMonthNumber === month }"
        :data-testid="`month-chip-${month}`"
        @click="pickInstrumentMonth(month)"
      >
        {{ month }}月
      </button>
    </div>

    <div
      v-if="meta.key === 'observation'"
      class="status-tabs"
      role="tablist"
      aria-label="观测状态筛选"
      data-testid="obs-status-tabs"
    >
      <button
        v-for="tab in observationTabs"
        :key="tab.value || 'all'"
        type="button"
        role="tab"
        class="btn status-tab"
        :class="{ active: statusFilter === tab.value }"
        :data-testid="`obs-status-tab-${tab.value || 'all'}`"
        @click="setStatusTab(tab.value)"
      >
        {{ tab.label }}
      </button>
    </div>

    <div
      v-if="meta.key === 'instrument' && chosenCal"
      class="selection-bar"
      data-testid="instrument-selection-bar"
      role="region"
      aria-label="已选校准记录"
    >
      <div class="selection-info">
        <span class="selection-title">已选校准（按记录身份绑定，翻页、插入或更正都不会换记录）：</span>
        <strong data-testid="chosen-cal-info">
          #{{ chosenCal.id }} · {{ chosenCal['仪器编号'] || '—' }} ·
          {{ chosenCal['仪器名称'] || '—' }} · 校准日期 {{ chosenCal['校准日期'] || '—' }} ·
          {{ chosenCal.status }}
        </strong>
      </div>
      <label class="selection-target">
        同步到观测
        <select v-model="targetObsId" data-testid="target-observation">
          <option value="" disabled>选择待复核观测记录</option>
          <option v-for="obs in pendingObservations" :key="obs.id" :value="String(obs.id)">
            #{{ obs.id }} {{ obs['观测时间'] || '' }} {{ obs['仪器编号'] || '' }}（{{ obs.status }}）
          </option>
        </select>
      </label>
      <button
        type="button"
        class="btn primary"
        data-testid="sync-link"
        :disabled="!targetObsId || syncing"
        @click="syncSelection"
      >
        {{ syncing ? '同步中…' : '同步选择到观测清单' }}
      </button>
      <button type="button" class="btn ghost" data-testid="clear-chosen" @click="clearChosen">清除</button>
      <p
        v-if="syncMessage"
        class="sync-message"
        :class="{ error: syncError }"
        data-testid="sync-message"
        role="status"
      >
        {{ syncMessage }}
      </p>
    </div>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th v-if="meta.key === 'observation'" key="calibration-link">校准依据 / 复核回执</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="String(row.id)"
          :data-testid="`row-${row.id}`"
          :data-status="String(row.status)"
          :data-selected="meta.key === 'instrument' && chosenCalId === row.id ? 'true' : undefined"
          :class="{ 'row-chosen': meta.key === 'instrument' && chosenCalId === row.id }"
        >
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td v-if="meta.key === 'observation'" class="link-col-cell">
            <ObservationLinkCell :row="row" @pick="openPicker" />
          </td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-if="meta.key === 'instrument'"
              type="button"
              class="link choose-link"
              :class="{ chosen: chosenCalId === row.id }"
              :data-testid="`select-calibration-${row.id}`"
              @click="chooseCal(row)"
            >
              {{ chosenCalId === row.id ? '✓ 已选为依据' : '选用为复核依据' }}
            </button>
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              :disabled="
                meta.key === 'observation' &&
                action === '记录确认' &&
                !canSign(row)
              "
              :title="
                meta.key === 'observation' && action === '记录确认' && !canSign(row)
                  ? '请先同步有效的仪器校准记录；已撤回的依据需重新选择'
                  : undefined
              "
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + (meta.key === 'observation' ? 3 : 2)" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <Pagination
      :page="page"
      :total="total"
      :size="size"
      @update:page="onPageChange"
      @update:size="onSizeChange"
    />

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <CalibrationPicker
      v-model="pickerOpen"
      :observation="activeObs"
      @linked="onPickerLinked"
    />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import Pagination from '@/components/Pagination.vue'
import CalibrationPicker from '@/components/CalibrationPicker.vue'
import ObservationLinkCell from '@/components/ObservationLinkCell.vue'
import {
  createEntry,
  downloadEntries,
  fetchResourcePage,
  linkCalibration,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)

const rows = ref<EntryRow[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(10)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const history = ref({ month: '', date_from: '', date_to: '' })
const statusFilter = ref('')
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

const observationTabs = [
  { label: '全部', value: '' },
  { label: '待确认', value: '待确认' },
  { label: '草稿', value: '草稿' },
  { label: '已确认', value: '已确认' },
  { label: '已撤回', value: '已撤回' },
]

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

const instrumentMonthNumber = computed(() => {
  const token = history.value.month.trim()
  if (/^\d{1,2}$/.test(token)) return Number(token)
  const matched = token.match(/^\d{4}-(\d{1,2})$/)
  return matched ? Number(matched[1]) : 0
})

function buildQuery(): Record<string, string | number> {
  const params: Record<string, string | number> = { page: page.value, size: size.value }
  for (const [key, value] of Object.entries(filters.value)) {
    if (value.trim()) params[key] = value.trim()
  }
  if (meta.key === 'instrument') {
    if (history.value.month) params.month = history.value.month
    if (history.value.date_from) params.date_from = history.value.date_from
    if (history.value.date_to) params.date_to = history.value.date_to
  }
  if (statusFilter.value) params.status = statusFilter.value
  return params
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
    || (error instanceof Error && error.name === 'AbortError')
}

let requestNumber = 0
let abortController: AbortController | null = null
let pollTimer: ReturnType<typeof setInterval> | null = null

async function reload(options: { silent?: boolean } = {}) {
  const current = ++requestNumber
  abortController?.abort()
  const controller = new AbortController()
  abortController = controller
  if (!options.silent) errorMessage.value = ''
  try {
    const payload = await fetchResourcePage(meta.key, buildQuery(), controller.signal)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (isAbortError(error) || current !== requestNumber) return
    if (!options.silent) {
      errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
    }
  }
}

function onPageChange(target: number) {
  page.value = target
  void reload()
}

function onSizeChange(value: number) {
  size.value = value
  page.value = 1
  void reload()
}

function setStatusTab(value: string) {
  statusFilter.value = value
  page.value = 1
  void reload()
}

function searchFilters() {
  page.value = 1
  void reload()
}

function resetFilters() {
  filters.value = {}
  history.value = { month: '', date_from: '', date_to: '' }
  statusFilter.value = ''
  page.value = 1
  void reload()
}

function pickInstrumentMonth(month: number) {
  history.value.month = String(month)
  page.value = 1
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    const params: Record<string, string> = {}
    for (const [key, value] of Object.entries(buildQuery())) {
      if (key !== 'page' && key !== 'size') params[key] = String(value)
    }
    await downloadEntries(meta.key, params)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    page.value = 1
    await reload()
    if (meta.key === 'instrument') await loadPendingObservations()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

// ------------------------------------------------------- 仪器页选择并同步

const chosenCalId = ref<number | null>(null)
const chosenCal = ref<EntryRow | null>(null)
const targetObsId = ref('')
const pendingObservations = ref<EntryRow[]>([])
const syncing = ref(false)
const syncMessage = ref('')
const syncError = ref(false)

function chooseCal(row: EntryRow) {
  chosenCalId.value = row.id
  chosenCal.value = row
  syncMessage.value = ''
  syncError.value = false
}

function clearChosen() {
  chosenCalId.value = null
  chosenCal.value = null
  targetObsId.value = ''
  syncMessage.value = ''
  syncError.value = false
}

async function loadPendingObservations() {
  try {
    const payload = await fetchResourcePage('observation', { size: 100 })
    pendingObservations.value = payload.items.filter(
      (obs) => obs.status === '待确认' || obs.status === '草稿',
    )
  } catch {
    // 目标观测清单读取失败不阻塞仪器清单浏览。
  }
}

async function syncSelection() {
  if (!chosenCal.value || !targetObsId.value) return
  syncing.value = true
  syncMessage.value = ''
  syncError.value = false
  try {
    const scope: Record<string, string> = {}
    for (const [key, value] of Object.entries(filters.value)) {
      if (value.trim()) scope[key] = value.trim()
    }
    if (history.value.month) scope.month = history.value.month
    if (history.value.date_from) scope.date_from = history.value.date_from
    if (history.value.date_to) scope.date_to = history.value.date_to
    const result = await linkCalibration(Number(targetObsId.value), chosenCal.value.id, scope)
    if (!result.ok) {
      syncError.value = true
      syncMessage.value = result.message || '同步失败'
      return
    }
    syncError.value = false
    syncMessage.value =
      `已同步到观测 #${targetObsId.value}：校准记录 #${chosenCal.value.id} ` +
      `（${chosenCal.value['仪器编号'] || ''} ${chosenCal.value['仪器名称'] || ''}，` +
      `校准日期 ${chosenCal.value['校准日期'] || ''}）。可在「观测记录」页按该记录签审。`
    await loadPendingObservations()
  } catch (error) {
    syncError.value = true
    syncMessage.value = error instanceof Error ? error.message : '同步失败'
  } finally {
    syncing.value = false
  }
}

// ------------------------------------------------------- 观测页选择弹窗

const pickerOpen = ref(false)
const activeObs = ref<EntryRow | null>(null)

function openPicker(row: EntryRow) {
  activeObs.value = row
  pickerOpen.value = true
}

async function onPickerLinked() {
  pickerOpen.value = false
  await reload()
}

function canSign(row: EntryRow): boolean {
  if (meta.key !== 'observation') return true
  return row['校准记录ID'] != null && row['校准有效'] !== false
}

onMounted(() => {
  void reload()
  if (meta.key === 'observation') {
    // 另一窗口撤回/更正后，清单轮询即可暴露“该条已变化”。
    pollTimer = setInterval(() => void reload({ silent: true }), 3000)
  }
  if (meta.key === 'instrument') void loadPendingObservations()
})

onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
  abortController?.abort()
})
</script>

<style scoped>
.month-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: -4px 0 12px;
}
.month-chip {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 12px;
}
.month-chip.active {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.status-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}
.status-tab {
  min-height: 32px;
  padding: 4px 12px;
  font-size: 12px;
}
.status-tab.active {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
  font-weight: 700;
}
.selection-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  background: #fff;
  border: 1px solid var(--brand);
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 12px;
  box-shadow: 0 4px 14px rgb(31 111 235 / 8%);
}
.selection-info {
  flex: 1 1 100%;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}
.selection-title {
  color: var(--muted);
  font-size: 12px;
}
.selection-target {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--muted);
}
.selection-target select {
  padding: 6px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: #fff;
  font: inherit;
  min-width: 260px;
}
.sync-message {
  flex: 1 1 100%;
  margin: 0;
  font-size: 12px;
  color: #166534;
}
.sync-message.error {
  color: #b42318;
}
.row-chosen {
  background: #eef5ff;
}
.choose-link.chosen {
  color: var(--brand);
  font-weight: 700;
}
.link-col-cell {
  min-width: 260px;
}
.row-actions .link:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
