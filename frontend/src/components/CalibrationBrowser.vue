<template>
  <div class="calibration-browser" :data-testid="`${prefix}-browser-root`">
    <form class="filter-bar browser-filter" @submit.prevent="search">
      <label class="filter-item">
        <span>仪器名称</span>
        <input
          v-model="form['仪器名称']"
          :data-testid="`${prefix}-filter-仪器名称`"
          placeholder="按仪器名称检索（同名设备）"
        />
      </label>
      <label class="filter-item">
        <span>仪器编号</span>
        <input
          v-model="form['仪器编号']"
          :data-testid="`${prefix}-filter-仪器编号`"
          placeholder="设备身份编号，如 TP-B02"
        />
      </label>
      <label class="filter-item">
        <span>校准月份</span>
        <input
          v-model="form.month"
          type="month"
          :data-testid="`${prefix}-filter-校准月份`"
        />
      </label>
      <label class="filter-item">
        <span>校准日期起</span>
        <input v-model="form.date_from" type="date" :data-testid="`${prefix}-filter-校准日期-from`" />
      </label>
      <label class="filter-item">
        <span>校准日期止</span>
        <input v-model="form.date_to" type="date" :data-testid="`${prefix}-filter-校准日期-to`" />
      </label>
      <button class="btn primary" type="submit" :data-testid="`${prefix}-query`">查询</button>
      <button class="btn ghost" type="button" :data-testid="`${prefix}-reset`" @click="resetQuery">
        重置条件
      </button>
    </form>

    <div class="month-chips" role="group" aria-label="按校准月份快捷筛选">
      <button
        v-for="month in 12"
        :key="month"
        type="button"
        class="btn month-chip"
        :class="{ active: activeMonth === month }"
        :data-testid="`month-chip-${month}`"
        @click="pickMonth(month)"
      >
        {{ month }}月
      </button>
    </div>

    <p v-if="error" class="error-text browser-error" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="browser-hint" role="status">正在读取校准历史…</p>

    <div class="table-scroll">
      <table class="data-table candidate-table">
        <thead>
          <tr>
            <th class="col-pick">选择</th>
            <th>仪器编号</th>
            <th>仪器名称</th>
            <th>校准日期</th>
            <th>校准结果</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in rows"
            :key="String(row.id)"
            :data-testid="`candidate-row-${row.id}`"
            :data-selected="selectedId === row.id ? 'true' : 'false'"
            :data-status="String(row.status)"
            :class="{ 'row-selected': selectedId === row.id, 'row-withdrawn': row.status === '已撤回' }"
          >
            <td class="col-pick">
              <button
                type="button"
                class="btn pick-btn"
                :class="{ primary: selectedId === row.id }"
                :data-testid="`candidate-select-${row.id}`"
                :aria-pressed="selectedId === row.id"
                :disabled="row.status === '已撤回'"
                :title="row.status === '已撤回' ? '该校准记录已撤回，不能选用' : `选用校准记录 #${row.id}`"
                @click="choose(row)"
              >
                {{ row.status === '已撤回' ? '已撤回' : selectedId === row.id ? '已选' : '选用' }}
              </button>
            </td>
            <td class="code-cell">{{ row['仪器编号'] ?? '—' }}</td>
            <td>{{ row['仪器名称'] ?? '—' }}</td>
            <td class="date-cell">{{ row['校准日期'] ?? '—' }}</td>
            <td>{{ row['校准结果'] ?? '—' }}</td>
            <td>
              <span class="status-badge" :class="`status-${row.status}`">{{ row.status }}</span>
            </td>
          </tr>
          <tr v-if="!rows.length && !loading">
            <td colspan="6" class="empty-state">当前筛选范围没有校准记录，可调整名称、编号或日期范围后重选</td>
          </tr>
        </tbody>
      </table>
    </div>

    <Pagination
      :page="page"
      :total="total"
      :size="size"
      :id-prefix="paginationPrefix"
      @update:page="onPageChange"
      @update:size="onSizeChange"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import Pagination from '@/components/Pagination.vue'
import { fetchResourcePage, getEntry } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type BrowserForm = {
  仪器名称: string
  仪器编号: string
  month: string
  date_from: string
  date_to: string
}

const props = withDefaults(
  defineProps<{
    scope?: Partial<BrowserForm>
    selectedId?: number | null
    pageSize?: number
    /** 控件 testid 前缀（弹窗内传 picker）。 */
    prefix?: string
    /** 分页组件 testid 前缀。 */
    paginationPrefix?: string
    /** 静默轮询刷新间隔（毫秒），0 关闭。 */
    refreshInterval?: number
  }>(),
  {
    scope: () => ({}),
    selectedId: null,
    pageSize: 10,
    prefix: 'browser',
    paginationPrefix: 'candidate',
    refreshInterval: 3000,
  },
)

const emit = defineEmits<{
  (event: 'update:selectedId', id: number | null): void
  (event: 'select', row: EntryRow): void
  (event: 'scope-change', scope: BrowserForm): void
}>()

const form = ref<BrowserForm>({
  仪器名称: props.scope['仪器名称'] ?? '',
  仪器编号: props.scope['仪器编号'] ?? '',
  month: props.scope.month ?? '',
  date_from: props.scope.date_from ?? '',
  date_to: props.scope.date_to ?? '',
})

const rows = ref<EntryRow[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(props.pageSize)
const loading = ref(false)
const error = ref('')

let requestSeq = 0
let abortController: AbortController | null = null
let refreshTimer: ReturnType<typeof setInterval> | null = null

const activeMonth = computed(() => {
  const token = form.value.month.trim()
  if (/^\d{1,2}$/.test(token)) return Number(token)
  const match = token.match(/^\d{4}-(\d{1,2})$/)
  return match ? Number(match[1]) : 0
})

function buildParams(targetPage: number): Record<string, string | number> {
  const params: Record<string, string | number> = { page: targetPage, size: size.value }
  if (form.value['仪器名称'].trim()) params['仪器名称'] = form.value['仪器名称'].trim()
  if (form.value['仪器编号'].trim()) params['仪器编号'] = form.value['仪器编号'].trim()
  if (form.value.month.trim()) params.month = form.value.month.trim()
  if (form.value.date_from) params.date_from = form.value.date_from
  if (form.value.date_to) params.date_to = form.value.date_to
  return params
}

async function load(silent = false) {
  const seq = ++requestSeq
  abortController?.abort()
  const controller = new AbortController()
  abortController = controller
  if (!silent) loading.value = true
  error.value = ''
  try {
    const payload = await fetchResourcePage('instrument', buildParams(page.value), controller.signal)
    if (seq !== requestSeq) return
    rows.value = payload.items
    total.value = payload.total
    syncSelectedRow(payload.items)
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') return
    if (err instanceof Error && err.name === 'AbortError') return
    if (seq !== requestSeq) return
    error.value = err instanceof Error ? err.message : '校准历史读取失败'
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

/** 选择按记录 id 跟随：当前页数据刷新后，用最新行数据更新选中快照。 */
function syncSelectedRow(pageRows: EntryRow[]) {
  if (props.selectedId == null) return
  const fresh = pageRows.find((row) => row.id === props.selectedId)
  if (fresh) emit('select', fresh)
}

async function restoreSelected() {
  if (props.selectedId == null) return
  const inPage = rows.value.find((row) => row.id === props.selectedId)
  if (inPage) {
    emit('select', inPage)
    return
  }
  try {
    const row = await getEntry('instrument', props.selectedId)
    emit('select', row)
  } catch {
    // 记录可能已被删除；父级通过 link-status 给出失效提示。
  }
}

function search() {
  page.value = 1
  emit('scope-change', { ...form.value })
  void load()
}

function resetQuery() {
  form.value = { 仪器名称: '', 仪器编号: '', month: '', date_from: '', date_to: '' }
  page.value = 1
  emit('scope-change', { ...form.value })
  void load()
}

function pickMonth(month: number) {
  form.value.month = String(month)
  search()
}

function onPageChange(target: number) {
  page.value = target
  void load()
}

function onSizeChange(value: number) {
  size.value = value
  page.value = 1
  void load()
}

function choose(row: EntryRow) {
  if (row.status === '已撤回') return
  emit('update:selectedId', row.id)
  emit('select', row)
}

function currentScope(): BrowserForm {
  return { ...form.value }
}

defineExpose({ reload: () => load(), currentScope, restoreSelected })

watch(
  () => props.selectedId,
  () => void restoreSelected(),
)

onMounted(() => {
  void load()
  void restoreSelected()
  if (props.refreshInterval > 0) {
    refreshTimer = setInterval(() => void load(true), props.refreshInterval)
  }
})

onBeforeUnmount(() => {
  if (refreshTimer) clearInterval(refreshTimer)
  abortController?.abort()
})
</script>

<style scoped>
.browser-filter {
  margin-bottom: 10px;
}
.month-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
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
.browser-error {
  margin: 4px 0 8px;
}
.browser-hint {
  color: var(--muted);
  font-size: 12px;
  margin: 4px 0 8px;
}
.candidate-table .col-pick {
  width: 84px;
  text-align: center;
}
.pick-btn {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 12px;
}
.row-selected {
  background: #eef5ff;
}
.row-withdrawn {
  color: var(--muted);
  background: #f4f4f5;
}
.code-cell {
  font-family: 'IBM Plex Mono', ui-monospace, monospace;
  white-space: nowrap;
}
.date-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.status-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  border: 1px solid var(--border);
  background: #fff;
}
.status-已确认 {
  color: #166534;
  background: #dcfce7;
  border-color: #86efac;
}
.status-待确认 {
  color: #92400e;
  background: #fef3c7;
  border-color: #fcd34d;
}
.status-草稿 {
  color: #334155;
  background: #e2e8f0;
  border-color: #cbd5e1;
}
.status-已撤回 {
  color: #b42318;
  background: #fee4e2;
  border-color: #fda29b;
}
</style>
