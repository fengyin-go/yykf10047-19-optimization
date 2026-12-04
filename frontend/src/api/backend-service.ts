import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, LinkStatus, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export type ResourceParams = Record<string, string | number | undefined | null>

function buildQuery(params: ResourceParams): URLSearchParams {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  }
  return query
}

/** 单页查询：分页与历史筛选由服务端完成，选择状态按记录 id 保持。 */
export async function fetchResourcePage(
  key: string,
  params: ResourceParams = {},
  signal?: AbortSignal,
): Promise<PageResult<EntryRow>> {
  const query = buildQuery(params)
  const response = await request(`/api/${key}?${query.toString()}`, { signal })
  if (!response.ok) throw new Error('业务数据读取失败')
  return (await response.json()) as PageResult<EntryRow>
}

/** 兼容旧调用：拉取全部页（导出/统计等场景）。 */
export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  let result: PageResult<EntryRow> | null = null
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    result = (await response.json()) as PageResult<EntryRow>
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function getEntry(key: string, id: number, signal?: AbortSignal): Promise<EntryRow> {
  const response = await request(`/api/${key}/${id}`, { signal })
  if (!response.ok) throw new Error('记录读取失败')
  return (await response.json()) as EntryRow
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

/** 更正登记字段（如更正校准日期），服务端保留更正留痕。 */
export async function updateEntry(
  key: string,
  id: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ values }),
  })
  return (await response.json()) as ActionResult
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return (await response.json()) as ActionResult
}

/** 把一条具体的仪器校准记录同步到观测待复核清单。 */
export async function linkCalibration(
  observationId: number,
  calibrationId: number,
  scope?: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/observation/${observationId}/link-calibration`, {
    method: 'POST',
    body: JSON.stringify({ calibration_id: calibrationId, scope }),
  })
  return (await response.json()) as ActionResult
}

export async function fetchLinkStatus(observationId: number): Promise<LinkStatus> {
  const response = await request(`/api/observation/${observationId}/link-status`)
  if (!response.ok) throw new Error('校准关联状态读取失败')
  return (await response.json()) as LinkStatus
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return (await response.json()) as OverviewResult
}
