<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Document, ChatDotRound, List, DataAnalysis, Setting, Refresh, ArrowRight, Check, SwitchButton, TrendCharts } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { request, transport, ApiError } from './api'
import type { Demo, Product, Content, Publication, Conversation, Lead, Followup, Deal, Metrics } from './types'
import ContentWorkspace from './features/ContentWorkspace.vue'
import CrmWorkspace from './features/CrmWorkspace.vue'
import FollowupWorkspace from './features/FollowupWorkspace.vue'
import MetricsWorkspace from './features/MetricsWorkspace.vue'
const AnalyticsWorkspace = defineAsyncComponent(() => import('./features/AnalyticsWorkspace.vue'))
const route=useRoute(),router=useRouter()
const nav=[{id:'content',title:'内容工作台',sub:'资料与内容交付',icon:Document},{id:'conversations',title:'咨询与线索',sub:'接待与需求确认',icon:ChatDotRound},{id:'followups',title:'跟进台',sub:'任务与模拟签约',icon:List},{id:'metrics',title:'结果看板',sub:'同源指标与明细',icon:DataAnalysis},{id:'analytics',title:'经营分析',sub:'业务分布与数据导出',icon:TrendCharts}]
const active=computed(()=>nav.find(n=>n.id===route.params.workspace)??nav[0]!)
const demo=ref<Demo>(),product=ref<Product>(),contents=ref<Content[]>([]),publications=ref<Publication[]>([]),conversations=ref<Conversation[]>([]),leads=ref<Lead[]>([]),followups=ref<Followup[]>([]),deals=ref<Deal[]>([]),metrics=ref<Metrics>()
const loading=ref(false),busy=ref(false),error=ref(''),loginCode=ref(''),mode=ref('template'),settings=ref(false),initializing=ref(true)
const productForm=reactive({name:'',specification:'',moq:100,quote_policy:'',usage:''})
async function refresh(){loading.value=true;try{const data=await Promise.all([request<Demo>('/demo'),request<Product>('/products/current'),request<Content[]>('/contents'),request<Publication[]>('/publications'),request<Conversation[]>('/conversations'),request<Lead[]>('/leads'),request<Followup[]>('/followups'),request<Deal[]>('/deals'),request<Metrics>('/metrics')]);[demo.value,product.value,contents.value,publications.value,conversations.value,leads.value,followups.value,deals.value,metrics.value]=data;error.value=''}finally{loading.value=false}}
async function action(work:()=>Promise<unknown>,success='操作已保存'){if(busy.value)return;busy.value=true;error.value='';try{await work();if(transport.authenticated)await refresh();ElMessage.success(success)}catch(e){error.value=e instanceof Error?e.message:'操作失败';if(e instanceof ApiError&&e.status===409)error.value+=' 请刷新数据后核对当前版本。';ElMessage.error(error.value)}finally{busy.value=false}}
async function login(){await action(async()=>{const s=await request<{csrf_token:string}>('/auth/login',{code:loginCode.value});transport.csrf=s.csrf_token;transport.authenticated=true},'已进入工作台')}
async function init(){try{demo.value=await request<Demo>('/demo');const s=await request<{authenticated:boolean;csrf_token?:string}>('/auth/session');transport.authenticated=s.authenticated;transport.csrf=s.csrf_token??'';if(s.authenticated)await refresh()}catch(e){error.value=e instanceof Error?e.message:'无法连接本地服务'}finally{initializing.value=false}}
async function reset(){try{await ElMessageBox.confirm('将恢复合成样本基线，当前轮次中的内容、咨询和签约将不再显示。此操作只影响本地演示数据。','恢复演示基线',{confirmButtonText:'确认恢复基线',cancelButtonText:'保留当前数据',type:'warning'});await action(async()=>{await request('/demo/reset',{confirmation:'RESET',expected_run_id:transport.runId})},'已恢复基线并开始新轮次')}catch{}}
function editProduct(){if(product.value)Object.assign(productForm,product.value);settings.value=true}
async function saveProduct(){await action(async()=>{if(!product.value)return;await request('/products/versions',{expected_version:product.value.version,name:productForm.name,specification:productForm.specification,moq:productForm.moq,quote_policy:productForm.quote_policy,usage:productForm.usage});settings.value=false},'资料新版本已保存，待发布内容需重新审核')}
const analyticsRefresh = ref(0)
async function refreshPage() {
  await action(async () => {}, '数据已刷新')
  if (!error.value && active.value.id === 'analytics') analyticsRefresh.value++
}
onMounted(init)
</script>
<template>
 <div v-if="initializing" class="boot-state" role="status">正在连接本地工作台…</div>
 <div v-else-if="!transport.authenticated" class="login-layout">
  <div class="login-brand"><div class="wordmark">百源堂<span>获客工作台</span></div><h1>让每一次咨询，<br>有来源、有跟进。</h1><p>内容运营 · 客户接待 · 销售协同</p><div class="login-boundary">本地合成数据演示<br>不连接真实发布、客户消息或资金系统</div></div>
  <form class="login-form" @submit.prevent="login"><h2>登录工作台</h2><p>使用本地服务配置的演示访问码。</p><el-alert v-if="error" :title="error" type="error" :closable="false"/><label for="access-code">演示访问码</label><el-input id="access-code" v-model="loginCode" type="password" show-password placeholder="输入访问码" autocomplete="current-password"/><p class="hint">未修改本地配置时，访问码为 demo-2026。仅用于本机演示，不是企业身份认证。</p><el-button type="primary" native-type="submit" :loading="busy" :disabled="!loginCode">进入工作台 <el-icon><ArrowRight/></el-icon></el-button><el-button v-if="error" text @click="init">重新连接服务</el-button></form>
 </div>
 <div v-else class="app-layout">
  <a class="skip-link" href="#main-content">跳到工作区</a>
  <aside class="sidebar"><div class="wordmark">百源堂<span>获客工作台</span></div><div class="nav-caption">业务工作区</div><nav aria-label="主导航"><router-link v-for="item in nav" :key="item.id" :to="'/'+item.id" :class="{active:active.id===item.id}" :aria-label="item.title" :aria-current="active.id===item.id?'page':undefined"><el-icon><component :is="item.icon"/></el-icon><span>{{item.title}}<small>{{item.sub}}</small></span><span v-if="item.id==='followups'" class="nav-count">{{followups.filter(f=>f.state==='pending').length}}</span></router-link></nav><div class="sidebar-bottom"><span class="status-dot"/>本地工作空间<small>单活动 · 业务闭环</small><button @click="editProduct"><el-icon><Setting/></el-icon>产品资料管理</button></div></aside>
  <div class="main-layout"><header class="topbar"><div class="breadcrumb">工作空间 <span>/</span> {{active.title}}</div><div class="top-actions"><el-tag type="warning" effect="plain">合成数据 · 外部动作模拟</el-tag><el-select v-model="mode" aria-label="内容生成模式" class="mode-select"><el-option label="离线模板（非模型）" value="template"/><el-option label="远程模型" value="remote" :disabled="!demo?.remote_available"/></el-select><el-button text :icon="Refresh" :disabled="busy" @click="reset">恢复基线</el-button><el-button text :icon="SwitchButton" aria-label="退出登录" @click="action(async()=>{await request('/auth/logout',{});transport.authenticated=false},'已退出')"/></div></header>
   <main id="main-content" class="workspace" :aria-busy="busy||loading"><div class="page-heading"><div><h1>{{active.title}}</h1><p>{{({content:'从产品事实到可交付内容，每一步保留版本与来源。',conversations:'接住客户需求，再交接给合适的下一步。',followups:'把已确认的需求，推进为有记录的业务结果。',metrics:'同一批数据、统一口径，每个结果都可追溯。',analytics:'查看活动漏斗、渠道贡献和待办，导出当前活动的数据快照。'} as Record<string,string>)[active.id]}}</p></div><el-button :icon="Refresh" :loading="loading" :disabled="busy" @click="refreshPage">刷新数据</el-button></div>
    <el-alert v-if="error" class="error-banner" :title="error" type="error" show-icon :closable="false"/>
    <ContentWorkspace v-if="active.id==='content'&&product" :product="product" :contents="contents" :publications="publications" :mode="mode" :busy="busy" :action="action" @edit-product="editProduct" @open-conversation="router.push('/conversations')"/>
    <CrmWorkspace v-if="active.id==='conversations'" :conversations="conversations" :initial-conversation="typeof route.query.conversation === 'string' ? route.query.conversation : undefined" :initial-lead="typeof route.query.lead === 'string' ? route.query.lead : undefined" :leads="leads" :publications="publications" :busy="busy" :mode="mode" :action="action"/>
    <FollowupWorkspace v-if="active.id==='followups'" :followups="followups" :leads="leads" :deals="deals" :busy="busy" :action="action" :demo-clock="demo?.demo_clock??'2026-12-08'"/>
    <AnalyticsWorkspace v-if="active.id === 'analytics'" :revision="transport.revision" :run-id="transport.runId" :refresh-key="analyticsRefresh" :refreshing="loading || busy" />
     <MetricsWorkspace v-if="active.id==='metrics'&&metrics" :metrics="metrics" :revision="transport.revision"/>
    <footer class="workspace-footer"><span>演示业务日期 {{demo?.demo_clock}} · 所有样本不可作为实际使用或采购依据</span><span :title="transport.runId">运行 {{transport.runId.slice(0,12)}} · 数据版本 {{transport.revision}}</span></footer>
   </main>
  </div>
 </div>
 <el-drawer v-model="settings" title="产品资料管理" size="min(560px, 100%)"><p class="hint">保存会追加资料版本，不覆盖历史内容。已批准内容需基于新资料重新检查。</p><el-form label-position="top" @submit.prevent="saveProduct"><el-form-item label="产品名称"><el-input v-model="productForm.name" maxlength="100"/></el-form-item><el-form-item label="规格"><el-input v-model="productForm.specification"/></el-form-item><el-form-item label="起订量（瓶）"><el-input-number v-model="productForm.moq" :min="1" :max="1000000"/></el-form-item><el-form-item label="报价策略"><el-input v-model="productForm.quote_policy"/></el-form-item><el-form-item label="用途与适用边界"><el-input v-model="productForm.usage" type="textarea" :rows="4"/></el-form-item><el-button type="primary" native-type="submit" :loading="busy">保存为新版本</el-button></el-form><h3>事实来源</h3><div v-for="fact in product?.facts" :key="fact.fact_id" class="fact-row"><strong>{{fact.display}}</strong><small>{{fact.fact_id}} · {{fact.source}} · {{fact.status}}</small></div></el-drawer>
</template>
