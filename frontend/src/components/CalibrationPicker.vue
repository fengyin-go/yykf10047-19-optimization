<template>
  <div v-if="modelValue" class="modal-backdrop" data-testid="calibration-picker" @click.self="close">
    <div class="modal picker-modal" role="dialog" aria-modal="true" aria-label="选择仪器校准记录">
      <header class="picker-head">
        <div>
          <h3>选择对应观测时间的校准记录</h3>
          <p class="picker-context">
            观测 #{{ observation?.id ?? '—' }} · 观测时间 {{ observation?.['观测时间'] ?? '—' }}
            · 仪器编号 {{ observation?.['仪器编号'] ?? '—' }}
          </p>
        </div>
        <button type="button" class="btn ghost" data-testid="picker-close" @click="close">关闭</button>
      </header>

      <CalibrationBrowser
        ref="browserRef"
        :scope="initialScope"
        :selected-id="selectedId"
        prefix="picker"
        pagination-prefix="picker"
        :refresh-interval="3000"
        @update:selected-id="selectedId = $event"
        @select="onSelect"
        @scope-change="onScopeChange"
      />

      <div
        v-if="chosen"
        class="picked-summary"
        :class="{ invalid: chosen.status === '已撤回' }"
        data-testid="picked-summary"
      >
        <template v-if="chosen.status === '已撤回'">
          <strong>所选校准记录 #{{ chosen.id }} 已撤回，不能作为复核依据。</strong>
          <span>请改选其他有效记录；系统不会用同名的另一台仪器自动替代。</span>
        </template>
        <template v-else>
          <span>已选校准记录 <strong data-testid="picked-cal-id">#{{ chosen.id }}</strong></span>
          <span data-testid="picked-cal-info">
            {{ chosen['仪器编号'] }} · {{ chosen['仪器名称'] }} · 校准日期 {{ chosen['校准日期'] }}
            · 结果 {{ chosen['校准结果'] }} · {{ chosen.status }}
          </span>
        </template>
      </div>
      <p v-if="pickerError" class="error-text picker-error" role="alert" data-testid="picker-error">
        {{ pickerError }}
      </p>

      <footer class="picker-foot">
        <button type="button" class="btn" data-testid="cancel-picker" @click="close">取消</button>
        <button
          type="button"
          class="btn primary"
          data-testid="confirm-link"
          :disabled="!chosen || chosen.status === '已撤回' || linking"
          @click="confirmLink"
        >
          {{ linking ? '同步中…' : '同步到观测待复核清单' }}
        </button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

import CalibrationBrowser from '@/components/CalibrationBrowser.vue'
import { linkCalibration } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type Scope = {
  仪器名称?: string
  仪器编号?: string
  month?: string
  date_from?: string
  date_to?: string
}

const props = defineProps<{
  modelValue: boolean
  observation: EntryRow | null
}>()

const emit = defineEmits<{
  (event: 'update:modelValue', value: boolean): void
  (event: 'linked', payload: { observationId: number; calibration: EntryRow }): void
}>()

const browserRef = ref<InstanceType<typeof CalibrationBrowser> | null>(null)
const selectedId = ref<number | null>(null)
const chosen = ref<EntryRow | null>(null)
const linking = ref(false)
const pickerError = ref('')
const initialScope = ref<Scope>({})

const storageKey = (observationId: number) => `calib-scope:${observationId}`

function buildScope(obs: EntryRow): Scope {
  try {
    const saved = localStorage.getItem(storageKey(obs.id))
    if (saved) return JSON.parse(saved) as Scope
  } catch {
    /* 隐私模式等场景下忽略本地缓存 */
  }
  const scope: Scope = {}
  // 已有关联时按原仪器名称恢复范围；首次选择时用观测登记的仪器编号收敛到对应设备。
  if (obs['校准仪器名称']) scope['仪器名称'] = String(obs['校准仪器名称'])
  const code = String(obs['仪器编号'] ?? '').trim()
  if (code && !code.startsWith('OBSE-')) scope['仪器编号'] = code
  if (obs['观测时间']) scope.date_to = String(obs['观测时间']).slice(0, 10)
  return scope
}

function snapshotFromObservation(obs: EntryRow): EntryRow | null {
  if (obs['校准记录ID'] == null) return null
  return {
    id: Number(obs['校准记录ID']),
    status: String(obs['校准当前状态'] ?? ''),
    pending: false,
    abnormal: false,
    仪器编号: obs['校准仪器编号'] ?? '',
    仪器名称: obs['校准仪器名称'] ?? '',
    校准日期: obs['校准日期'] ?? '',
    校准结果: obs['校准结果'] ?? '',
  } as EntryRow
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open || !props.observation) return
    pickerError.value = ''
    initialScope.value = buildScope(props.observation)
    selectedId.value = props.observation['校准记录ID'] != null
      ? Number(props.observation['校准记录ID'])
      : null
    chosen.value = snapshotFromObservation(props.observation)
  },
)

function onSelect(row: EntryRow) {
  chosen.value = row
  pickerError.value = ''
}

function onScopeChange(scope: Scope) {
  if (!props.observation) return
  try {
    localStorage.setItem(storageKey(props.observation.id), JSON.stringify(scope))
  } catch {
    /* ignore */
  }
}

function close() {
  emit('update:modelValue', false)
}

async function confirmLink() {
  if (!props.observation || !chosen.value) return
  if (chosen.value.status === '已撤回') {
    pickerError.value = '所选校准记录已撤回，请重新选择有效记录'
    return
  }
  linking.value = true
  pickerError.value = ''
  try {
    const scope = browserRef.value?.currentScope() ?? initialScope.value
    const result = await linkCalibration(props.observation.id, chosen.value.id, scope as Record<string, string>)
    if (!result.ok) {
      pickerError.value = result.message || '关联失败'
      return
    }
    emit('linked', { observationId: props.observation.id, calibration: chosen.value })
    emit('update:modelValue', false)
  } catch (error) {
    pickerError.value = error instanceof Error ? error.message : '同步失败'
  } finally {
    linking.value = false
  }
}
</script>

<style scoped>
.picker-modal {
  width: min(1080px, 100%);
  padding: 18px 20px;
}
.picker-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.picker-head h3 {
  margin: 0 0 4px;
  font-size: 18px;
}
.picker-context {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
}
.picked-summary {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 12px 0 0;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: #f0f7ff;
  font-size: 13px;
}
.picked-summary.invalid {
  background: #fef3f2;
  border-color: #fda29b;
  color: #b42318;
}
.picker-error {
  margin: 8px 0 0;
}
.picker-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 14px;
}
</style>
