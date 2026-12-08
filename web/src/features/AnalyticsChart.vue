<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use, type EChartsCoreOption, type ECharts } from 'echarts/core'
import { BarChart, FunnelChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, AriaComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
use([BarChart,FunnelChart,GridComponent,TooltipComponent,LegendComponent,AriaComponent,SVGRenderer])
const props=defineProps<{option:EChartsCoreOption;label:string}>()
const host=ref<HTMLDivElement>();let chart:ECharts|undefined;let observer:ResizeObserver|undefined
function render(){chart?.setOption({...props.option,animation:false,aria:{enabled:true},textStyle:{fontFamily:'Segoe UI, Microsoft YaHei, sans-serif'}},{notMerge:true})}
onMounted(()=>{if(!host.value)return;chart=init(host.value,undefined,{renderer:'svg'});render();if(typeof ResizeObserver!=='undefined'){observer=new ResizeObserver(()=>chart?.resize());observer.observe(host.value)}})
watch(()=>props.option,render,{deep:true})
onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose();chart=undefined})
</script>
<template><div ref="host" class="analytics-chart" role="img" :aria-label="label"/></template>
<style scoped>.analytics-chart{width:100%;height:310px;min-width:0}@media(max-width:560px){.analytics-chart{height:300px}}</style>
