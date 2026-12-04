<template>
  <div class="link-cell" :data-testid="`obs-link-${row.id}`">
    <template v-if="linked">
      <div class="link-line">
        <span class="link-ref" :data-testid="`obs-link-ref-${row.id}`">
          校准 #{{ row['校准记录ID'] }} · {{ row['校准仪器编号'] ?? '—' }} ·
          {{ row['校准仪器名称'] ?? '—' }} · {{ row['校准日期'] ?? '—' }}
        </span>
        <span class="status-badge" :class="badgeClass">{{ row['校准当前状态'] || '未知状态' }}</span>
      </div>

      <div
        v-if="!isValid"
        class="stale-alert"
        role="alert"
        :data-testid="`link-stale-${row.id}`"
      >
        <strong>该条校准已变化/失效：</strong>{{ row['校准失效原因'] || '关联记录不可用' }}
        <span class="stale-note">不会自动改用同名的另一台仪器，请按原范围重新选择。</span>
        <button
          type="button"
          class="btn primary small"
          :data-testid="`reselect-${row.id}`"
          @click="emit('pick', row)"
        >
          重新选择
        </button>
      </div>

      <div v-else class="link-actions">
        <button
          type="button"
          class="link"
          :data-testid="`change-calibration-${row.id}`"
          @click="emit('pick', row)"
        >
          更换校准记录
        </button>
      </div>

      <div
        v-if="latestReceipt"
        class="receipt-line"
        :data-testid="`receipt-${row.id}`"
        title="历史复核回执"
      >
        回执 {{ latestReceipt['回执编号'] }}：采用
        {{ latestReceipt['仪器编号'] }} / {{ latestReceipt['仪器名称'] }}
        / 校准日期 {{ latestReceipt['校准日期'] }}（{{ latestReceipt['签审结果'] }}）
      </div>
    </template>

    <template v-else>
      <span class="link-empty">尚未关联校准依据</span>
      <button
        type="button"
        class="btn small primary"
        :data-testid="`pick-calibration-${row.id}`"
        @click="emit('pick', row)"
      >
        选择校准记录
      </button>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { EntryRow, Receipt } from '@/data/types'

const props = defineProps<{ row: EntryRow }>()
const emit = defineEmits<{ (event: 'pick', row: EntryRow): void }>()

const linked = computed(() => props.row['校准记录ID'] != null)
const isValid = computed(() => props.row['校准有效'] === true)
const latestReceipt = computed<Receipt | null>(() => {
  const receipts = props.row['复核回执'] as Receipt[] | undefined
  return receipts && receipts.length ? receipts[receipts.length - 1] : null
})
const badgeClass = computed(() => {
  const status = String(props.row['校准当前状态'] ?? '')
  return `status-${status}`
})
</script>

<style scoped>
.link-cell {
  min-width: 240px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
}
.link-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.link-ref {
  color: #1f2937;
}
.status-badge {
  display: inline-block;
  padding: 1px 7px;
  border-radius: 999px;
  font-size: 11px;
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
.status-已撤回 {
  color: #b42318;
  background: #fee4e2;
  border-color: #fda29b;
}
.stale-alert {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px 10px;
  border: 1px solid #fda29b;
  border-radius: 8px;
  background: #fef3f2;
  color: #b42318;
}
.stale-note {
  color: #912018;
}
.link-actions {
  display: flex;
  gap: 8px;
}
.receipt-line {
  padding: 6px 8px;
  border-radius: 6px;
  background: #f0f7ff;
  border: 1px solid #bfdbfe;
  color: #1e40af;
  line-height: 1.5;
}
.link-empty {
  color: var(--muted);
}
.btn.small {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 12px;
  align-self: flex-start;
}
</style>
