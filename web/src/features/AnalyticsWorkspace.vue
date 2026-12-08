<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Refresh } from '@element-plus/icons-vue'
import { request, money, labels } from '../api'
import { downloadArchive, taskLabels, statusLabels, type Analytics, type PowerBiExport } from '../analytics'
import AnalyticsChart from './AnalyticsChart.vue'
const props=defineProps<{revision:number;runId:string;refreshKey:number;refreshing:boolean}>()
const data=ref<Analytics>(),loading=ref(false),exporting=ref(false),error=ref('');let sequence=0
const humanTodos = ref<Record<string, string>>({})
async function load() {
  const call = ++sequence
  loading.value = true
  error.value = ''
  try {
    const result = await request<Analytics>('/analytics')
    if (call !== sequence) return
    data.value = result
    humanTodos.value = {}
    if (result.pending.human_todo_ids.length) {
      const todos = await request<{ id: string; conversation_id: string }[]>('/human-todos')
      if (call === sequence) humanTodos.value = Object.fromEntries(todos.map(todo => [todo.id, todo.conversation_id]))
    }
  } catch (e) {
    if (call === sequence) error.value = e instanceof Error ? e.message : '分析数据读取失败'
  } finally {
    if (call === sequence) loading.value = false
  }
}
watch(() => props.runId, () => { data.value = undefined; humanTodos.value = {} })
watch(() => [props.revision, props.runId, props.refreshKey], load, { immediate: true })
onBeforeUnmount(() => { sequence++ })
async function exportData() {
  if (exporting.value || props.refreshing) return
  exporting.value = true
  try {
    downloadArchive(await request<PowerBiExport>('/exports/powerbi'))
    ElMessage.success('已开始下载 Power BI 数据包。导入说明见压缩包。')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '导出失败，请重试')
  } finally {
    exporting.value = false
  }
}

const channelName = (channel: string) => labels[channel] ?? (channel === 'unknown' ? '未识别来源' : channel)
const funnel=computed(()=>({tooltip:{trigger:'item',renderMode:'richText'},series:[{type:'funnel',left:'8%',top:22,bottom:20,width:'84%',sort:'none',min:0,max:Math.max(1,...(data.value?.funnel??[]).map(stage=>stage.value)),minSize:'0%',maxSize:'100%',gap:9,label:{show:true,position:'inside',formatter:'{b}  {c}',color:'#fff',fontSize:12},itemStyle:{borderWidth:0},data:(data.value?.funnel??[]).map((s,i)=>({name:s.label,value:s.value,itemStyle:{color:['#617c84','#2b746c','#62886b','#8b6b45'][i%4]}}))}]}))
const channels=computed(()=>({tooltip:{trigger:'axis',renderMode:'richText',axisPointer:{type:'shadow'}},legend:{bottom:0,itemWidth:11,itemHeight:11,textStyle:{color:'#52685e'}},grid:{left:12,right:30,top:16,bottom:65,containLabel:true},xAxis:{type:'value',minInterval:1,splitLine:{lineStyle:{color:'#edf1ed'}}},yAxis:{type:'category',data:(data.value?.channels??[]).map(c=>channelName(c.channel)),axisTick:{show:false}},series:[{name:'去重线索',key:'total',color:'#9badb2'},{name:'有效线索',key:'effective',color:'#2b746c'},{name:'签约客户',key:'deal_customers',color:'#8b6b45'}].map(s=>({name:s.name,type:'bar',barMaxWidth:20,itemStyle:{color:s.color},data:(data.value?.channels??[]).map(c=>c[s.key as 'total'|'effective'|'deal_customers'])}))}))
const taskKinds=computed(()=>Array.from(new Set(data.value?.tasks.map(t=>t.kind)??[])))
const taskStates=computed(()=>Array.from(new Set(data.value?.tasks.map(t=>t.status)??[])))
const statusColors:Record<string,string>={success:'#2b746c',failed:'#b25c52',failure:'#b25c52',degraded:'#b48b47',handoff:'#64899b',human_modified:'#88765b',pending:'#9aabb1',completed:'#2b746c',cancelled:'#b4beb7'}
const taskOption=computed(()=>({tooltip:{trigger:'axis',renderMode:'richText',axisPointer:{type:'shadow'}},legend:{bottom:0,type:'scroll',itemWidth:11,itemHeight:11},grid:{left:12,right:25,top:15,bottom:55,containLabel:true},xAxis:{type:'value',minInterval:1,splitLine:{lineStyle:{color:'#edf1ed'}}},yAxis:{type:'category',data:taskKinds.value.map(k=>taskLabels[k]??k),axisTick:{show:false}},series:taskStates.value.map(status=>({name:statusLabels[status]??status,type:'bar',stack:'task-status',barMaxWidth:24,itemStyle:{color:statusColors[status]??'#7b8d80'},data:taskKinds.value.map(kind=>data.value?.tasks.find(t=>t.kind===kind&&t.status===status)?.count??0)}))}))
const pendingRows = computed(() => [
  ...(data.value?.pending.human_todo_ids ?? []).map(id => ({
    id, type: '待人工处理', to: { path: '/conversations', query: { conversation: humanTodos.value[id] } },
    action: humanTodos.value[id] ? '查看关联咨询' : '打开咨询工作区',
  })),
  ...(data.value?.pending.unfollowed_lead_ids ?? []).map(id => ({
    id, type: '有效线索尚未完成跟进', to: { path: '/conversations', query: { lead: id } }, action: '查看线索与联系许可',
  })),
])
</script>

<template>
  <section class="analytics-toolbar">
    <div>
      <strong>当前活动快照</strong>
      <p>合成数据 · 计算版本 {{ data?.calculation_version ?? '—' }}</p>
    </div>
    <el-button type="primary" :icon="Download" :loading="exporting" :disabled="refreshing" @click="exportData">导出 Power BI 数据包</el-button>
  </section>
  <div v-if="error" class="error-banner">
    <el-alert :title="error" type="error" :closable="false" show-icon />
    <div class="action-row"><el-button :icon="Refresh" :loading="loading" @click="load">重新读取分析</el-button></div>
  </div>
  <p v-if="loading && !data" role="status" class="hint">正在读取活动数据…</p>
  <div v-if="data" :aria-busy="loading" class="analytics-grid">
    <section class="panel">
      <div class="panel-heading"><h2>业务阶段漏斗</h2><el-tag type="info" effect="plain">人数 · 去重</el-tag></div>
      <AnalyticsChart v-if="data.funnel.some(s => s.value > 0)" :option="funnel" label="各业务阶段去重人数，下方提供具体数字" />
      <el-empty v-else description="当前活动尚无线索数据" />
      <div class="stage-values"><span v-for="stage in data.funnel" :key="stage.stage">{{ stage.label }} <strong>{{ stage.value }}</strong></span></div>
      <p class="hint">已跟进统计有效线索中已完成跟进的去重人数。签约并不要求已完成跟进，所以后两个阶段的人数可能相等或反转。</p>
    </section>
    <section class="panel">
      <div class="panel-heading"><h2>渠道贡献</h2><el-tag type="info" effect="plain">首个留资来源</el-tag></div>
      <AnalyticsChart v-if="data.channels.length" :option="channels" label="各渠道去重线索、有效线索和签约客户数量" />
      <el-empty v-else description="暂无渠道贡献记录" />
      <div v-if="data.channels.length" class="stage-values" aria-label="各渠道签约金额">
        <span v-for="channel in data.channels" :key="channel.channel">{{ channelName(channel.channel) }}签约金额 <strong>{{ money(channel.signed_cents) }}</strong></span>
      </div>
      <p class="hint">渠道没有独立费用。首个留资来源用于统计线索及未作废签约。</p>
    </section>
    <section class="panel analytics-full">
      <div class="panel-heading"><h2>任务执行分布</h2><span class="hint">按任务类型与执行状态分组</span></div>
      <AnalyticsChart v-if="data.tasks.length" :option="taskOption" label="各任务类型按成功、降级、转人工、失败等状态堆叠统计" />
      <el-empty v-else description="暂无任务执行记录" />
    </section>
    <section class="panel analytics-full">
      <div class="panel-heading">
        <div><h2>业务待办</h2><p class="hint">待人工处理 {{ data.pending.human_todos }} 项 · 尚未完成跟进的有效线索 {{ data.pending.unfollowed_effective }} 条</p></div>
      </div>
      <p class="hint">尚未跟进包含已取消任务或无联系许可的线索。请先核对联系许可。</p>
      <ul v-if="pendingRows.length" class="pending-list">
        <li v-for="row in pendingRows" :key="row.id">
          <div><strong>{{ row.type }}</strong><small>{{ row.id }}</small></div>
          <router-link class="analytics-link" :to="row.to" :aria-label="`${row.action} ${row.id}`">{{ row.action }}</router-link>
        </li>
      </ul>
      <el-empty v-else description="当前没有待人工处理或未跟进的有效线索" />
    </section>
  </div>
</template>

<style scoped>
.analytics-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 20px; margin-bottom: 24px; }
.analytics-toolbar strong { font-size: 14px; }
.analytics-toolbar p { font-size: 12px; color: #657873; margin: 8px 0 0; }
.analytics-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px; }
.analytics-full { grid-column: 1 / -1; }
.stage-values { display: flex; flex-wrap: wrap; gap: 10px 14px; font-size: 12px; color: #657873; justify-content: center; }
.stage-values strong { color: #233734; font-variant-numeric: tabular-nums; margin-left: 5px; }
.pending-list { list-style: none; margin: 0; padding: 0; }
.pending-list li { display: flex; justify-content: space-between; align-items: center; gap: 4px 16px; flex-wrap: wrap; border-top: 1px solid #e3ebe4; padding: 12px 0; }
.pending-list strong { font-size: 13px; }
.pending-list small { display: block; overflow-wrap: anywhere; }
.analytics-link { color: #23685d; text-decoration: underline; text-underline-offset: 4px; display: inline-flex; align-items: center; min-height: 44px; font-size: 13px; }
@media (max-width: 1100px) { .analytics-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 560px) { .analytics-toolbar { align-items: stretch; flex-direction: column; } .analytics-grid { gap: 16px; } }
</style>