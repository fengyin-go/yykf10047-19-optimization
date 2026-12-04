/** 工作台的记录、分页结果与操作回执。 */

export type Receipt = {
  回执编号: string
  观测记录ID: number
  观测时间: string
  观测指标?: string
  校准记录ID: number
  仪器编号: string
  仪器名称: string
  校准日期: string
  校准结果?: string
  签审动作: string
  签审结果: string
  回执时间: string
}

export type CorrectionRecord = {
  字段: string
  原值: string
  新值: string
  更正时间: string
}

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  /** 仪器校准：稳定设备身份；观测记录：所用仪器编号 */
  仪器编号?: string
  仪器名称?: string
  校准日期?: string
  校准结果?: string
  观测时间?: string
  观测指标?: string
  测量数值?: string
  负责人?: string
  附注?: string
  /** 观测记录上同步的校准关联快照与实时校验结果（列表接口附加） */
  校准记录ID?: number
  校准仪器编号?: string
  校准仪器名称?: string
  校准关联时间?: string
  校准关联范围?: string
  校准关联状态?: string
  校准有效?: boolean
  校准失效原因?: string
  校准当前状态?: string
  复核回执?: Receipt[]
  更正记录?: CorrectionRecord[]
  [field: string]: any
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult<T = EntryRow> = {
  items: T[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
}

export type LinkStatus = {
  observation_id: number
  linked: boolean
  valid: boolean
  reason: string
  changed?: boolean
  calibration_id?: number | null
  instrument_code?: string
  instrument_name?: string
  calibration_date?: string
  calibration_result?: string
  linked_at?: string
  scope?: string
  calibration_status?: string | null
  live?: {
    instrument_code: string
    instrument_name: string
    calibration_date: string
    calibration_result: string
    status: string
  }
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
