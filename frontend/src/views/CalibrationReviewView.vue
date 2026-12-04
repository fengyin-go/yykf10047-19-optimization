<template>
  <section class="page review-page" data-testid="calibration-review">
    <header class="page-head">
      <div>
        <h2>仪器校准 · 观测复核工作台</h2>
        <p class="page-desc">
          左侧是仪器登记的校准筛选清单（同名设备按仪器编号区分，分页与筛选均在服务端）；
          右侧是观测待复核清单。选中的校准按记录 id 同步到观测后，才可按实际校准记录签审。
        </p>
      </div>
    </header>

    <div class="review-grid">
      <section class="review-pane candidate-pane" aria-label="仪器校准筛选清单">
        <h3 class="pane-title">仪器登记 · 校准筛选清单</h3>
        <CalibrationBrowser
          :key="`browser-${activeObs?.id ?? 'none'}`"
          ref="browserRef"
          :scope="browserScope"
          :selected-id="chosenId"
          prefix="review"
          pagination-prefix="review"
          :refresh-interval="3000"
          @update:selected-id="chosenId = $event"
          @select="onCandidateSelect"
        />
        <div class="sync-bar">
          <p class="sync-target" data-testid="review-active-obs">
            当前观测：
            <template v-if="activeObs">
              #{{ activeObs.id }} · {{ activeObs['观测时间'] }} · 仪器编号 {{ activeObs['仪器编号'] }} · {{ activeObs.status }}
            </template>
            <span v-else>请在右侧选择一条观测记录</span>
          </p>
          <button
            type="button"
            class="btn primary"
            data-testid="review-sync"
            :disabled="!activeObs || !chosenRow || chosenRow.status === '已撤回' || syncing"
            @click="syncToObservation"
          >
            {{ syncing ? '同步中…' : '把所选校准同步到该观测' }}
          </button>
          <p v-if="message" class="review-message" :class="{ error: messageError }" data-testid="review-message" role="status">
            {{ message }}
          </p>
        </div>
      </section>

      <section class="review-pane queue-pane" aria-label="观测待复核清单">
        <h3 class="pane-title">观测待复核清单</h3>
        <p class="queue-hint">每一条观测都显示当前同步的校准依据；撤回或更正会即时标红，失效后须重新选择。</p>
        <div class="queue-list" data-testid="review-queue">
          <button
            v-for="obs in queue"
            :key="obs.id"
            type="button"
            class="queue-card"
            :class="{ active: activeObs?.id === obs.id }"
            :data-testid="`queue-obs-${obs.id}`"
            @click="activate(obs)"
          >
            <span class="queue-head">
              <strong>#{{ obs.id }} {{ obs['观测指标'] ?? '' }}</strong>
              <span class="status-badge" :class="`status-${obs.status}`">{{ obs.status }}</span>
            </span>
            <span class="queue-meta">
              观测时间 {{ obs['观测时间'] }} · 仪器编号 {{ obs['仪器编号'] }}
            </span>
            <ObservationLinkCell :row="obs" @pick="activateAndRefocus" />
          </button>
          <p v-if="!queue.length" class="empty-state">暂无观测记录</p>
        </div>

        <div v-if="activeObs" class="sign-panel" data-testid="review-sign-panel">
          <h4>签审</h4>
          <ObservationLinkCell :row="activeObs" @pick="activateAndRefocus" />
          <button
            type="button"
            class="btn primary sign-btn"
            :data-testid="`queue-confirm-${activeObs.id}`"
            :disabled="!canSign(activeObs) || confirming"
            :title="canSign(activeObs) ? '按关联的实际校准记录签审' : '请先同步有效校准记录'"
            @click="confirmObservation"
          >
            {{ confirming ? '签审中…' : '按实际校准记录签审（记录确认）' }}
          </button>
          <p v-if="signMessage" class="review-message" :class="{ error: signError }" data-testid="review-sign-message" role="alert">
            {{ signMessage }}
          </p>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import CalibrationBrowser from '@/components/CalibrationBrowser.vue'
import ObservationLinkCell from '@/components/ObservationLinkCell.vue'
import { fetchResourcePage, linkCalibration, runAction } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type Scope = {
  仪器名称?: string
  仪器编号?: string
  month?: string
  date_from?: string
  date_to?: string
}

const queue = ref<EntryRow[]>([])
const activeObs = ref<EntryRow | null>(null)
const chosenId = ref<number | null>(null)
const chosenRow = ref<EntryRow | null>(null)
const syncing = ref(false)
const confirming = ref(false)
const message = ref('')
const messageError = ref(false)
const signMessage = ref('')
const signError = ref(false)
const browserRef = ref<InstanceType<typeof CalibrationBrowser> | null>(null)

let pollTimer: ReturnType<typeof setInterval> | null = null

const browserScope = computed<Scope>(() => buildScope(activeObs.value))

function storageKey(observationId: number) {
  return `calib-scope:${observationId}`
}

function buildScope(obs: EntryRow | null): Scope {
  if (!obs) return {}
  try {
    const saved = localStorage.getItem(storageKey(obs.id))
    if (saved) return JSON.parse(saved) as Scope
  } catch {
    /* ignore */
  }
  const scope: Scope = {}
  if (obs['校准仪器名称']) scope['仪器名称'] = String(obs['校准仪器名称'])
  const code = String(obs['仪器编号'] ?? '').trim()
  if (code && !code.startsWith('OBSE-')) scope['仪器编号'] = code
  if (obs['观测时间']) scope.date_to = String(obs['观测时间']).slice(0, 10)
  return scope
}

async function loadQueue(silent = false) {
  try {
    const payload = await fetchResourcePage('observation', { size: 100 })
    queue.value = payload.items
    if (activeObs.value) {
      const fresh = queue.value.find((item) => item.id === activeObs.value?.id)
      if (fresh) activeObs.value = fresh
    }
  } catch (error) {
    if (!silent) message.value = error instanceof Error ? error.message : '观测清单读取失败'
  }
}

function activate(obs: EntryRow) {
  activeObs.value = obs
  signMessage.value = ''
  // 恢复该观测已选校准的身份；浏览器因 key 变化按原范围重新挂载并回填。
  chosenId.value = obs['校准记录ID'] != null ? Number(obs['校准记录ID']) : null
  chosenRow.value = obs['校准记录ID'] != null
    ? ({
        id: Number(obs['校准记录ID']),
        status: String(obs['校准当前状态'] ?? ''),
        pending: false,
        abnormal: false,
        仪器编号: obs['校准仪器编号'] ?? '',
        仪器名称: obs['校准仪器名称'] ?? '',
        校准日期: obs['校准日期'] ?? '',
        校准结果: obs['校准结果'] ?? '',
      } as EntryRow)
    : null
}

function activateAndRefocus(obs: EntryRow) {
  activate(obs)
  // 左侧浏览器通过 :key 重建并恢复原范围，滚动到候选区。
  document.querySelector('.candidate-pane')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function onCandidateSelect(row: EntryRow) {
  chosenRow.value = row
  chosenId.value = row.id
  message.value = ''
}

async function syncToObservation() {
  if (!activeObs.value || !chosenRow.value) return
  syncing.value = true
  message.value = ''
  messageError.value = false
  try {
    const scope = browserRef.value?.currentScope() ?? browserScope.value
    try {
      localStorage.setItem(storageKey(activeObs.value.id), JSON.stringify(scope))
    } catch {
      /* ignore */
    }
    const result = await linkCalibration(activeObs.value.id, chosenRow.value.id, scope as Record<string, string>)
    if (!result.ok) {
      messageError.value = true
      message.value = result.message
      return
    }
    messageError.value = false
    message.value = `已同步：观测 #${activeObs.value.id} 的校准依据为 #${chosenRow.value.id}（${chosenRow.value['仪器编号']} ${chosenRow.value['仪器名称']} / ${chosenRow.value['校准日期']}），两份清单现在一致。`
    await loadQueue()
  } catch (error) {
    messageError.value = true
    message.value = error instanceof Error ? error.message : '同步失败'
  } finally {
    syncing.value = false
  }
}

function canSign(obs: EntryRow): boolean {
  return obs['校准记录ID'] != null && obs['校准有效'] === true
}

async function confirmObservation() {
  if (!activeObs.value) return
  confirming.value = true
  signMessage.value = ''
  signError.value = false
  try {
    const result = await runAction('observation', activeObs.value.id, '记录确认')
    if (!result.ok) {
      signError.value = true
      signMessage.value = result.message
      return
    }
    signError.value = false
    const receipt = result.entry?.['复核回执']?.slice(-1)[0]
    signMessage.value = receipt
      ? `签审完成，回执 ${receipt['回执编号']}：采用 ${receipt['仪器编号']} ${receipt['仪器名称']} / 校准日期 ${receipt['校准日期']}。`
      : '签审完成'
    await loadQueue()
  } catch (error) {
    signError.value = true
    signMessage.value = error instanceof Error ? error.message : '签审失败'
  } finally {
    confirming.value = false
  }
}

onMounted(() => {
  void loadQueue()
  pollTimer = setInterval(() => void loadQueue(true), 3000)
})

onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<style scoped>
.review-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.review-pane {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 14px 16px;
  min-width: 0;
}
.pane-title {
  margin: 0 0 10px;
  font-size: 16px;
}
.sync-bar {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.sync-target {
  flex: 1 1 100%;
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.review-message {
  flex: 1 1 100%;
  margin: 0;
  font-size: 12px;
  color: #166534;
  line-height: 1.6;
}
.review-message.error {
  color: #b42318;
}
.queue-hint {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--muted);
}
.queue-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 560px;
  overflow-y: auto;
  padding-right: 4px;
}
.queue-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  text-align: left;
  background: #fafbfc;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
  font: inherit;
}
.queue-card.active {
  border-color: var(--brand);
  box-shadow: 0 0 0 2px rgb(31 111 235 / 15%);
  background: #f5f9ff;
}
.queue-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.queue-meta {
  font-size: 12px;
  color: var(--muted);
}
.status-badge {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11px;
  border: 1px solid var(--border);
  background: #fff;
  white-space: nowrap;
}
.status-已确认 { color: #166534; background: #dcfce7; border-color: #86efac; }
.status-待确认 { color: #92400e; background: #fef3c7; border-color: #fcd34d; }
.status-草稿 { color: #334155; background: #e2e8f0; border-color: #cbd5e1; }
.status-已撤回 { color: #b42318; background: #fee4e2; border-color: #fda29b; }
.sign-panel {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.sign-panel h4 {
  margin: 0;
  font-size: 14px;
}
.sign-btn {
  align-self: flex-start;
}
@media (max-width: 1100px) {
  .review-grid {
    grid-template-columns: 1fr;
  }
}
</style>
