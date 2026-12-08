import { reactive } from 'vue'
export const transport = reactive({runId:'',revision:0,csrf:'',authenticated:false})
export class ApiError extends Error {constructor(public status:number, public code:string,message:string){super(message)}}
export async function request<T>(path:string,body?:unknown,key?:string):Promise<T>{
 const headers:Record<string,string>={'Accept':'application/json'}
 if(body!==undefined){headers['Content-Type']='application/json';if(path!='/auth/login'){headers['X-CSRF-Token']=transport.csrf;headers['X-Run-Id']=transport.runId;headers['Idempotency-Key']=key??crypto.randomUUID()}}
 const controller=new AbortController()
 const timeout=setTimeout(()=>controller.abort(),15000)
 try {
  const response=await fetch('/api/v1'+path,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers,signal:controller.signal,body:body===undefined?undefined:JSON.stringify(body)})
  const payload=await response.json()
  if(payload.meta){transport.runId=payload.meta.run_id??transport.runId;transport.revision=payload.meta.data_revision??transport.revision}
  if(!response.ok){if(response.status===401)transport.authenticated=false;throw new ApiError(response.status,payload.error?.code??'REQUEST_FAILED',payload.error?.message??'请求失败，请刷新后核对当前状态。')}
  return payload.data as T
 } catch(error) {
  if(error instanceof ApiError)throw error
  if(body!==undefined)throw new ApiError(0,'WRITE_RESULT_UNKNOWN','请求连接中断或响应超时，操作结果未知。请先刷新并核对记录，不要直接重复提交；模拟发布请核对回执。')
  throw new ApiError(0,controller.signal.aborted?'READ_TIMEOUT':'CONNECTION_FAILED',controller.signal.aborted?'读取超过15秒，请检查本地服务后刷新。':'无法读取服务响应，请检查本地服务后刷新。')
 } finally {clearTimeout(timeout)}
}
export const money=(cents:number)=>new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY',maximumFractionDigits:2}).format(cents/100)
export const metricValue=(name:string,value:number|null)=>value===null?'—':name==='acquisition_cost'?money(value):`${(value*100).toFixed(2)}%`
export const labels:Record<string,string>={effective_rate:'有效线索率',acquisition_cost:'有效线索成本',conversion_rate:'线索转化率',achievement_rate:'签约达成率',automation_rate:'自动化率',pending:'待处理',completed:'已完成',cancelled:'已取消',valid:'有效',invalid:'无效',BOT:'自动接待',WAITING_HUMAN:'等待人工',HUMAN:'人工接管',PASS:'未命中已知规则',REVIEW:'需人工复核',BLOCK:'已阻断',SIMULATED_SUCCESS:'模拟发布成功',UNKNOWN:'结果未知',douyin:'抖音',xiaohongshu:'小红书',active:'有效签约',void:'已作废'}
