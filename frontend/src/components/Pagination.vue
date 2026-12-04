<template>
  <nav class="pagination" :data-testid="tid('pagination')" aria-label="列表分页">
    <span class="page-info" :data-testid="tid('page-info')">
      第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条
    </span>
    <label class="page-size-label">
      每页
      <select
        class="page-size-select"
        :value="size"
        :data-testid="tid('page-size')"
        @change="onSizeChange"
      >
        <option v-for="option in sizeOptions" :key="option" :value="option">{{ option }} 条</option>
      </select>
    </label>
    <button
      type="button"
      class="btn page-btn"
      :data-testid="tid('page-prev')"
      :disabled="page <= 1"
      @click="go(page - 1)"
    >
      上一页
    </button>
    <template v-for="item in pageItems" :key="`${item.kind}-${item.value}`">
      <span v-if="item.kind === 'ellipsis'" class="page-ellipsis">…</span>
      <button
        v-else
        type="button"
        class="btn page-num"
        :class="{ active: item.value === page }"
        :data-testid="tid(`page-num-${item.value}`)"
        :aria-current="item.value === page ? 'page' : undefined"
        @click="go(item.value)"
      >
        {{ item.value }}
      </button>
    </template>
    <button
      type="button"
      class="btn page-btn"
      :data-testid="tid('page-next')"
      :disabled="page >= totalPages"
      @click="go(page + 1)"
    >
      下一页
    </button>
  </nav>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    page: number
    total: number
    size: number
    sizeOptions?: number[]
    /** 测试 id 前缀；弹窗/复核页内的分页与主表分页区分，避免严格定位冲突。 */
    idPrefix?: string
  }>(),
  { sizeOptions: () => [5, 10, 20, 50], idPrefix: '' },
)

const emit = defineEmits<{
  (event: 'update:page', value: number): void
  (event: 'update:size', value: number): void
}>()

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.size)))

const pageItems = computed<{ kind: 'page' | 'ellipsis'; value: number }[]>(() => {
  const pagesCount = totalPages.value
  const current = props.page
  if (pagesCount <= 7) {
    return Array.from({ length: pagesCount }, (_, index) => ({ kind: 'page' as const, value: index + 1 }))
  }
  const wanted = new Set<number>([1, pagesCount, current - 1, current, current + 1])
  const pages = [...wanted].filter((p) => p >= 1 && p <= pagesCount).sort((a, b) => a - b)
  const items: { kind: 'page' | 'ellipsis'; value: number }[] = []
  pages.forEach((p, index) => {
    if (index > 0 && p - pages[index - 1] > 1) items.push({ kind: 'ellipsis', value: 0 })
    items.push({ kind: 'page', value: p })
  })
  return items
})

function tid(name: string): string {
  return props.idPrefix ? `${props.idPrefix}-${name}` : name
}

function go(target: number) {
  if (target < 1 || target > totalPages.value || target === props.page) return
  emit('update:page', target)
}

function onSizeChange(event: Event) {
  const value = Number((event.target as HTMLSelectElement).value)
  emit('update:size', value)
}
</script>

<style scoped>
.pagination {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  font-size: 13px;
}
.page-info {
  color: var(--muted);
  margin-right: auto;
}
.page-size-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
}
.page-size-select {
  padding: 5px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: #fff;
  font: inherit;
}
.page-num.active {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
  font-weight: 700;
}
.page-ellipsis {
  color: var(--muted);
  padding: 0 2px;
}
</style>
