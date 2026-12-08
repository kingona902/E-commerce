import { strToU8, zipSync } from 'fflate'
export interface Analytics {calculation_version:string;totals:Record<string,number>;funnel:{stage:string;label:string;value:number}[];channels:{channel:string;total:number;effective:number;deal_customers:number;signed_cents:number}[];tasks:{kind:string;status:string;count:number}[];pending:{human_todos:number;unfollowed_effective:number;human_todo_ids:string[];unfollowed_lead_ids:string[]}}
export interface PowerBiExport {tables:Record<string,Record<string,unknown>[]>;export_meta:Record<string,unknown>}
export const taskLabels:Record<string,string>={content_generation:'内容生成',consultation_reply:'咨询答复',requirement_summary:'需求摘要',lead_merge:'线索归并',lead_dedup:'线索归并',followup_generation:'跟进任务生成',followup_create:'跟进任务生成',handoff:'人工接管',approval:'内容审批',deal:'模拟签约'}
export const statusLabels:Record<string,string>={success:'成功',failed:'失败',failure:'失败',degraded:'降级',handoff:'转人工',human_modified:'人工修改',pending:'待处理',completed:'完成',cancelled:'取消'}
/** Keep true numbers numeric and neutralize spreadsheet formulas in text. */
export function csvCell(value: unknown): string {
  if (value == null) return '""'
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '""'
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  let text = typeof value === 'object' ? (JSON.stringify(value) ?? '') : String(value)
  if (/^[\s\uFEFF]*[=+@\-＝＋＠－]/u.test(text) || /^[\t\r\n]/.test(text)) text = "'" + text
  return '"' + text.replaceAll('"', '""') + '"'
}

export function toCsv(rows: Record<string, unknown>[]): string {
  const columns = Array.from(new Set(rows.flatMap(Object.keys)))
  const lines = [columns.map(csvCell).join(',')]
  for (const row of rows) {
    lines.push(columns.map(column => csvCell(Object.hasOwn(row, column) ? row[column] : null)).join(','))
  }
  return '\uFEFF' + lines.join('\r\n') + '\r\n'
}

const importGuide = [
  '百源堂 · Power BI 本地分析数据包',
  '全部为合成演示数据，不代表真实经营业绩。',
  '解压后在 Power BI Desktop 选择 获取数据 > 文本/CSV，使用 UTF-8 编码和逗号分隔符，逐表导入。',
  '使用 id / lead_id / publication_id / run_id / campaign_id 建立关系。避免对连接后的子表行重复计算线索或金额。',
  '金额整数单位为分（见 metadata.json），显示元时除以 100。',
  '签约金额统计仅纳入 status=active 的签约记录。有效线索以 qualification=valid 为准。',
  '已完成跟进与已签约的线索集合不保证包含关系。渠道没有独立费用，不计算渠道 CAC。',
  'CSV 中可能被识别为公式的字符串已前置单引号。空表可跳过。',
  '导出是当前活动的离线数据快照。运行范围和计算版本见 metadata.json。',
].join('\r\n') + '\r\n'

export function exportArchive(data: PowerBiExport) {
  const files: Record<string, Uint8Array> = {}
  for (const [name, rows] of Object.entries(data.tables)) {
    if (!/^[a-z][a-z0-9_]*$/i.test(name)) throw new Error('导出表名称无效')
    files[`${name}.csv`] = strToU8(toCsv(rows))
  }
  files['metadata.json'] = strToU8(JSON.stringify(data.export_meta, null, 2))
  files['README.txt'] = strToU8(importGuide)
  return zipSync(files, { level: 6 })
}

export function downloadArchive(data: PowerBiExport) {
  const archive = exportArchive(data)
  const url = URL.createObjectURL(new Blob([new Uint8Array(archive)], { type: 'application/zip' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `baiyuantang-powerbi-${new Date().toISOString().slice(0, 10)}.zip`
  document.body.append(link)
  try {
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}