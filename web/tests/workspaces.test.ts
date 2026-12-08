import { mount, flushPromises } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { describe, expect, it, vi } from 'vitest'
import ContentWorkspace from '../src/features/ContentWorkspace.vue'
import FollowupWorkspace from '../src/features/FollowupWorkspace.vue'
import MetricsWorkspace from '../src/features/MetricsWorkspace.vue'
import type { Content, Product } from '../src/types'
const product:Product={id:'p2',version:2,name:'演示产品 A',specification:'500 mL/瓶',moq:200,quote_policy:'人工报价',usage:'合成用途',facts:[{fact_id:'moq',display:'200 瓶',source:'synthetic',status:'demo'}]}
const content:Content={id:'cv1',content_id:'c1',version:1,product_version_id:'p1',brief:{target_customer:'物业',channel:'douyin',goal:'咨询',format:'video'},blocks:[{type:'copy',text:'内容'}],rendered_text:'历史内容 100 瓶',provider_meta:{provider_mode:'template',model:'template',prompt_version:'v1',latency_ms:2},review:{id:'r1',verdict:'PASS',findings:[],approved:true,rule_version:'v1'},status:'STALE'}
const global={plugins:[ElementPlus]}
describe('workspace safeguards',()=>{
 it('shows normal empty content and calls real command wrapper to generate',async()=>{const action=vi.fn();const wrapper=mount(ContentWorkspace,{props:{product,contents:[],publications:[],mode:'template',busy:false,action},global});expect(wrapper.text()).toContain('从一份清晰的简报开始');expect(wrapper.text()).toContain('不是模型推理');await wrapper.find('form').trigger('submit');expect(action).toHaveBeenCalledOnce()})
 it('stale product version cannot be published and historical fact comes from bound version',async()=>{vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({data:[{...product,id:'p1',version:1,moq:100,facts:[{fact_id:'moq',display:'历史 100 瓶',source:'synthetic',status:'demo'}]}]})}));const wrapper=mount(ContentWorkspace,{props:{product,contents:[content],publications:[],mode:'template',busy:false,action:vi.fn()},global});await flushPromises();expect(wrapper.text()).toContain('旧批准已失效');expect(wrapper.text()).toContain('历史 100 瓶');const publish=wrapper.findAll('button').find(b=>b.text()==='模拟发布');expect(publish?.attributes('disabled')).toBeDefined();vi.unstubAllGlobals()})
 it('requires a valid lead before contract submission',()=>{const wrapper=mount(FollowupWorkspace,{props:{followups:[],leads:[],deals:[],busy:false,demoClock:'2026-12-08',action:vi.fn()},global});const button=wrapper.findAll('button').find(b=>b.text()==='确认录入模拟签约');expect(button?.attributes('disabled')).toBeDefined();expect(wrapper.text()).toContain('当前没有待处理任务')})
 it('renders undefined metrics as em dash instead of fabricated zero',()=>{const wrapper=mount(MetricsWorkspace,{props:{revision:1,metrics:{calculation_version:'v2',totals:{T:0,E:0,C:0,S:0,G:100,A:0,N:0},metrics:{effective_rate:{value:null,numerator:0,denominator:0,unit:'ratio',explanation:'没有线索'}}}},global});expect(wrapper.text()).toContain('分母为零，暂不计算');expect(wrapper.find('.metric-card strong').text()).toBe('—')})
})
