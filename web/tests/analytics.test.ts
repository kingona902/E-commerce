import { strFromU8, unzipSync } from 'fflate'
import { describe, expect, it } from 'vitest'
import { csvCell, exportArchive, toCsv } from '../src/analytics'

describe('Power BI export', () => {
  it.each(['=1+1', '+CMD', '-1', '@SUM(A1)', '  =1', '\ttext', '\rtext', '\ntext', '\uFEFF=1', '＝1'])(
    'neutralizes spreadsheet formula or control text %j',
    text => expect(csvCell(text)).toBe(`"'${text}"`),
  )

  it('writes UTF-8 BOM, CRLF, quotes and union headers while preserving primitive types', () => {
    expect(toCsv([{ id: '甲', note: '引号"及,逗号\n换行', amount_cents: -123 }, { id: '乙', consent: false }]))
      .toBe('\uFEFF"id","note","amount_cents","consent"\r\n"甲","引号""及,逗号\n换行",-123,""\r\n"乙","","",false\r\n')
  })

  it('writes each contract table, snapshot metadata and local import instructions', () => {
    const tables = {
      leads: [], publications: [], conversations: [], followups: [],
      deals: [{ id: 'deal-1', amount_cents: 12345, status: 'void' }], expenses: [], tasks: [], campaigns: [],
    }
    const exportMeta = { run_id: 'run-1', currency: 'CNY', money_unit: 'cents', simulated: true }
    const files = unzipSync(exportArchive({ tables, export_meta: exportMeta }))
    expect(Object.keys(files)).toEqual([...Object.keys(tables).map(name => `${name}.csv`), 'metadata.json', 'README.txt'])
    expect(strFromU8(files['deals.csv']!)).toContain('"deal-1",12345,"void"')
    expect(Array.from(files['leads.csv']!)).toEqual([0xef, 0xbb, 0xbf, 0x0d, 0x0a])
    expect(JSON.parse(strFromU8(files['metadata.json']!))).toEqual(exportMeta)
    expect(strFromU8(files['README.txt']!)).toContain('Power BI Desktop')
  })

  it('rejects unsafe archive entry names', () => {
    expect(() => exportArchive({ tables: { '../bad': [] }, export_meta: {} })).toThrow('导出表名称无效')
  })
})
