<template>
  <details v-if="LYH_meals.length" class="LYH_mealBook" @toggle="LYH_toggle">
    <summary>
      <span class="LYH_seal">食时</span>
      <strong>沿途食单</strong>
      <span class="LYH_caption">{{ LYH_meals.length }} 站 · {{ LYH_caption }}</span>
      <i aria-hidden="true">⌄</i>
    </summary>
    <div class="LYH_mealBody" v-if="LYH_open">
      <nav aria-label="按天查看用餐时间">
        <button type="button" v-for="LYH_n in LYH_days" :key="LYH_n" :aria-pressed="LYH_pick===LYH_n"
          @click="LYH_pick=LYH_n">第{{ LYH_n }}天</button>
      </nav>
      <div class="LYH_ticks" aria-hidden="true"><span>0 时</span><span>6</span><span>12</span><span>18</span><span>24 时</span></div>
      <ul :key="LYH_pick">
        <li v-for="(LYH_item,LYH_i) in LYH_current" :key="LYH_i" :style="{'--n':LYH_i}">
          <div class="LYH_mealTop"><time>{{ LYH_item.time }}</time><b>{{ LYH_item.name }}</b></div>
          <div class="LYH_scale" v-if="LYH_item.ranges.length" aria-hidden="true">
            <span v-for="([LYH_from,LYH_to],LYH_j) in LYH_item.ranges" :key="LYH_j"
              :style="LYH_span(LYH_from,Math.min(1440,LYH_to))"></span>
            <em v-if="LYH_item.start!==null" :style="LYH_span(LYH_item.start,LYH_item.start+LYH_item.stay)"></em>
          </div>
          <p>{{ LYH_item.stay ? '停留 '+LYH_item.stay+' 分 · ' : '' }}{{ LYH_item.label }}</p>
          <small v-if="LYH_item.change">{{ LYH_item.change }}</small>
        </li>
      </ul>
      <footer>青色为常规营业时段，朱色为计划停留。节假日以店方公告为准。</footer>
    </div>
  </details>
</template>

<script setup>
import { LYH_dayWindows } from '@/utils/LYH_schedule.js'
import {computed,ref,watch} from 'vue'
const LYH_props=defineProps({plan:{type:Object,required:true}})
const LYH_open=ref(false)
const LYH_pick=ref(1)
function LYH_toggle(LYH_e) { LYH_open.value=LYH_e.target.open }
function LYH_span(LYH_begin,LYH_end){
  return {left:LYH_begin/14.4+'%',width:Math.max(0,LYH_end-LYH_begin)/14.4+'%'}
}
function LYH_clock(LYH_min){
  return String(Math.floor(LYH_min/60)).padStart(2,'0')+':'+String(LYH_min%60).padStart(2,'0')
}
const LYH_meals=computed(()=>(LYH_props.plan.days||[]).flatMap(LYH_day=>(LYH_day.activities||[])
  .filter(LYH_a=>LYH_a.type==='food'||LYH_a.LYH_place_info?.kind==='food')
  .map(LYH_a=>{
    const LYH_info=LYH_a.LYH_place_info||{}
    const LYH_ranges=LYH_info.LYH_windows||[]
    const LYH_display=LYH_dayWindows(LYH_ranges)
    const LYH_time=/^(\d{1,2}):(\d\d)$/.exec(LYH_a.time)
    const LYH_start=LYH_time ? Number(LYH_time[1])*60+Number(LYH_time[2]) : null
    const LYH_len=Number(/(\d+)\s*分钟/.exec(LYH_a.duration)?.[1]||0)+60*Number(/(\d+(?:\.\d+)?)\s*小时/.exec(LYH_a.duration)?.[1]||0)
    const LYH_change=LYH_a.LYH_hours_change
    const LYH_label=LYH_ranges.map(([LYH_from,LYH_to])=>LYH_clock(LYH_from)+'–'+(LYH_to>1440?'次日'+LYH_clock(LYH_to-1440):LYH_clock(LYH_to))).join('、')
    return {day:LYH_day.day,name:LYH_a.name,time:LYH_a.time,start:LYH_start,stay:LYH_len,ranges:LYH_display,
      label:LYH_label?'营业 '+LYH_label:LYH_info.hours||'营业时间待核',
      ok:LYH_start!=null&&LYH_len>0&&(LYH_info.LYH_last_entry==null||LYH_start<=LYH_info.LYH_last_entry)&&LYH_display.some(([LYH_from,LYH_to])=>LYH_start>=LYH_from&&LYH_start+LYH_len<=LYH_to),
      change:!LYH_change?'':LYH_change.action==='move'?'因营业时段从 '+LYH_change.time+' 调整至 '+LYH_a.time:'原选的'+LYH_change.name+'在 '+LYH_change.time+' 无法完整用餐，已换店'}
  })))
const LYH_days=computed(()=>Array.from(new Set(LYH_meals.value.map(LYH_item=>LYH_item.day))))
const LYH_current=computed(()=>LYH_meals.value.filter(LYH_item=>LYH_item.day===LYH_pick.value))
const LYH_caption=computed(()=>{
  const LYH_pending=LYH_meals.value.filter(LYH_item=>!LYH_item.ok).length
  const LYH_changed=LYH_meals.value.filter(LYH_item=>LYH_item.change).length
  if(LYH_pending) return LYH_pending+' 站待核'
  return LYH_changed ? LYH_changed+' 处已调' : '时段相符'
})
watch(LYH_days,LYH_rows=>{if(!LYH_rows.includes(LYH_pick.value))LYH_pick.value=LYH_rows[0]},{immediate:true})
</script>

<style scoped>
.LYH_mealBook{margin:8px 0 12px;border-block:1px solid #ceba92;background:#fcf6e9;color:#213f38}
summary{display:flex;align-items:center;gap:10px;padding:10px;list-style:none;cursor:pointer;font:700 16px var(--LYH_title)}
summary::-webkit-details-marker{display:none}
.LYH_seal{font:700 12px var(--LYH_title);padding:4px 5px;background:#a4462c;color:#fff3d5;outline:1px solid #ffe4bc;outline-offset:-3px;transform:rotate(-4deg)}
summary i{margin-left:2px;font-style:normal;transition:transform .32s}
details[open] summary i{transform:rotate(.5turn)}
.LYH_caption{margin-left:auto;font-size:13px;color:#82512f}
.LYH_mealBody{padding:0 14px 12px}
nav{display:flex;gap:4px;overflow:auto;padding-bottom:6px}
button{flex:none;cursor:pointer;padding:6px 14px;border:none;background:#eee4cf;color:#1c4640;font:700 14px var(--LYH_title);transition:background .3s,color .3s}
button[aria-pressed=true]{color:#fcf3df;background:#21564f}
ul{list-style:none;padding:0;margin:0}
li{padding:10px 0;border-bottom:1px dashed #d7c6a6}
.LYH_mealTop{display:flex;gap:14px;align-items:baseline;font:700 15px var(--LYH_title)}
time{font:700 18px Georgia;color:#993e2b}
.LYH_scale{position:relative;height:8px;margin:10px 0;background:#eadfc7;overflow:hidden}
.LYH_scale span,.LYH_scale em{position:absolute;inset-block:0;background:#63988b;transform-origin:left}
.LYH_ticks{display:flex;justify-content:space-between;color:#7b6045;font:12px Georgia;margin:12px 0 0;padding-bottom:4px;border-bottom:1px dashed #c5aa82}
.LYH_scale em{background:#af3923;border-inline:1px solid #fff8df}
p,small,footer{margin:4px 0 0;font:13px/1.6 var(--LYH_text);color:#61543c}
small{color:#973617}
footer{margin-top:9px}
@media(prefers-reduced-motion:no-preference){
 li{animation:LYH_arrive .45s cubic-bezier(.18,1,.36,1) calc(55ms * var(--n)) backwards}
 .LYH_scale span,.LYH_scale em{animation:LYH_stroke .56s cubic-bezier(.2,1,.3,1) calc(80ms * var(--n)) backwards}
}
@keyframes LYH_arrive{from{opacity:0;translate:0 9px}}
@keyframes LYH_stroke{from{transform:scaleX(0)}}
</style>
