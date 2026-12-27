<template>
  <fieldset class="folio-pace">
    <legend>第二天起，最早几点出发？</legend>
    <div><button v-for="LYH_t in ['07:00','08:00','09:00']" type="button" :key="LYH_t" :aria-pressed="LYH_start === LYH_t" @click="LYH_start = LYH_t">{{ LYH_t }}</button>
      <input type="time" aria-label="自定最早出发时间" v-model="LYH_start" required />
    </div>
    <div><label>转场预留 <select v-model.number="LYH_buffer"><option v-for="LYH_m in [0,10,15,20,30,45]" :key="LYH_m" :value="LYH_m">{{ LYH_m }} 分</option></select></label>
      <label>至少休息 <select v-model.number="LYH_rest"><option v-for="LYH_h in [7,8,9,10,11,12]" :key="LYH_h" :value="LYH_h">{{ LYH_h }} 小时</option></select></label>
    </div>
    <small>按回酒店时间和次晨车程顺延，遇到冲突会提醒你。</small>
  </fieldset>
</template>
<script setup>
const LYH_start = defineModel('start')
const LYH_buffer = defineModel('buffer')
const LYH_rest = defineModel('rest')
</script>
<style scoped>
.folio-pace{margin:10px 0 18px;border:1px solid #b693615e;border-radius:10px;padding:10px;background:#faf4e6;min-width:0;color:#284944}
legend{font-weight:650;font-size:14px;padding:0 6px}
div{display:flex;flex-wrap:wrap;justify-content:space-between;gap:5px;margin-bottom:9px;font-size:13px;align-items:center}
button,input,select{border:1px solid #cfbea1;border-radius:6px;background:#fffcf4;padding:5px;color:inherit;font:inherit;cursor:pointer}
button{flex:1}
button[aria-pressed=true]{background:#185650;color:white;border-color:#185650}
small{color:#786046;font-size:12px}
</style>
