<template>
  <section class="LYH_week" aria-label="七天帖子与对话消息对比">
    <div class="LYH_weekNumbers" aria-live="polite">
      <time :datetime="rows[LYH_pick].date">{{ rows[LYH_pick].date.slice(5).replace('-', ' / ') }}</time>
      <div v-for="LYH_set of LYH_sets" :key="LYH_set.key" :style="{ '--ink': LYH_set.color }">
        <small>{{ LYH_set.label }}</small>
        <LYH_Count :value="rows[LYH_pick][LYH_set.key]" />
      </div>
    </div>
    <div class="LYH_plot" role="group" aria-label="选择日期，左右方向键可逐日比较"
      :style="{ '--cursor': LYH_pick }" @keydown="LYH_arrow">
      <button v-for="(LYH_row, LYH_i) in rows" type="button" :key="LYH_row.date"
        :tabindex="LYH_pick === LYH_i ? 0 : -1" :aria-pressed="LYH_pick === LYH_i"
        :aria-label="LYH_row.date+'，帖子 '+LYH_row.posts+'，对话消息 '+LYH_row.chats"
        @pointerenter="$event.pointerType==='mouse' && (LYH_pick = LYH_i)" @click="LYH_pick=LYH_i" @focus="LYH_pick=LYH_i">
        <div class="LYH_columns">
          <span v-for="LYH_set of LYH_sets" :key="LYH_set.key" :style="{
            '--ink': LYH_set.color, '--value': LYH_row[LYH_set.key]/LYH_max, '--delay': LYH_i*42+'ms'
          }"><b>{{ LYH_row[LYH_set.key] }}</b></span>
        </div>
        <small>{{ LYH_row.date.slice(5).replace('-','/') }}</small>
      </button>
    </div>
    <p>七日合计　{{ LYH_total('posts') }} 篇手记　·　{{ LYH_total('chats') }} 条对话消息</p>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import LYH_Count from './LYH_Count.vue'
const LYH_props = defineProps({ rows: {type: Array, required: true} })
const LYH_pick = ref(6)
const LYH_sets = [{key:'posts',label:'社区手记',color:'#ad4c33'}, {key:'chats',label:'对话消息',color:'#21625b'}]
const LYH_max = computed(() => Math.max(1,...LYH_props.rows.flatMap(LYH_row => [LYH_row.posts, LYH_row.chats])))
function LYH_total(LYH_key) {
  return LYH_props.rows.reduce((LYH_sum,LYH_row) => LYH_sum + LYH_row[LYH_key],0)
}
function LYH_arrow(LYH_event) {
  const LYH_target = { ArrowLeft: LYH_pick.value-1, ArrowRight: LYH_pick.value+1, Home: 0, End: 6 }[LYH_event.key]
  if (LYH_target == null) return
  LYH_event.preventDefault()
  LYH_event.currentTarget.querySelectorAll('button')[Math.max(0,Math.min(6,LYH_target))].focus()
}
</script>

<style scoped>
.LYH_weekNumbers {display:flex;align-items:center;justify-content:space-between;gap:8px;padding:13px 15px;background:#f4eddc;color:#523824}
.LYH_weekNumbers time {font:700 22px Georgia}
.LYH_weekNumbers div {display:flex;align-items:center;gap:7px;color:var(--ink)}
.LYH_weekNumbers span {font:700 24px Georgia}
.LYH_plot {height:200px;display:grid;grid-template-columns:repeat(7,1fr);position:relative;isolation:isolate;background:repeating-linear-gradient(0deg,#d2c4a850 0 1px,transparent 1px 42px);margin-top:10px}
.LYH_plot::before {content:"";position:absolute;z-index:-1;width:calc(100% / 7);height:100%;background:#c69d581c;border-bottom:2px solid #b5853e;transform:translateX(calc(100% * var(--cursor)));transition:transform .42s cubic-bezier(.21,1.24,.34,1)}
.LYH_plot button {appearance:none;border:none;background:none;color:#31463c;padding:0;cursor:pointer;display:flex;flex-direction:column;min-width:0;align-items:center;justify-content:end;gap:7px}
.LYH_columns {display:flex;align-items:end;justify-content:center;height:72%;gap:5px;width:100%}
.LYH_columns span {position:relative;width:23%;max-width:18px;background:var(--ink);height:calc(var(--value)*100%);border-radius:4px 4px 0 0;transform-origin:bottom}
.LYH_columns b {position:absolute;bottom:calc(100% + 4px);left:50%;transform:translateX(-50%);font:700 12px Georgia;opacity:0;color:var(--ink)}
.LYH_plot [aria-pressed=true] b {opacity:1}
.LYH_plot small {padding-bottom:6px;font:13px Georgia}
.LYH_week p {margin:12px 0 0;color:#805539;font-size:13px}
@media (prefers-reduced-motion:no-preference) {
  .LYH_in .LYH_columns span {animation:LYH_grow .65s cubic-bezier(.2,.95,.3,1) var(--delay) backwards}
}
@keyframes LYH_grow {from{transform:scaleY(0)}}
@media (max-width:1050px) {.LYH_weekNumbers {padding:8px}.LYH_weekNumbers div{flex-direction:column;gap:3px}.LYH_weekNumbers time{font-size:18px}.LYH_plot small{font-size:12px}}
</style>
