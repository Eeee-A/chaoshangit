<template>
  <aside v-if="LYH_review" class="LYH-road-note" aria-live="polite">
    <strong>{{ LYH_review.issue ? '行程待复核' : '车程有变化' }}</strong>
    <p>{{ LYH_review.issue || '左为原路书，右为本次驾车估时。确认前保留原安排。' }}</p>
    <div v-for="LYH_c in LYH_review.changes" :key="LYH_c.day">
      <b>第{{ LYH_c.day }}天</b> {{ LYH_c.summary }}
      <details v-if="LYH_c.stops.length">
        <summary>查看 {{ LYH_c.stops.length }} 处顺延</summary>
        <p v-for="(LYH_s,LYH_i) in LYH_c.stops" :key="LYH_i">{{ LYH_s.from }} → {{ LYH_s.to }}　{{ LYH_s.name }}</p>
      </details>
    </div>
    <button type="button" v-if="LYH_review.plan && !LYH_review.issue" :disabled="LYH_disabled" @click="$emit('apply')">采用新时间并保存</button>
  </aside>
</template>
<script setup>
defineProps({LYH_review:Object, LYH_disabled:Boolean})
defineEmits(['apply'])
</script>
<style scoped>
.LYH-road-note{font:14px/1.75 var(--LYH_text);font-variant-numeric:tabular-nums;background:#fff8e9;border-left:3px solid #a3462b;color:#294744;padding:14px 16px;margin:12px 0;overflow-wrap:anywhere}
strong{font:700 18px var(--LYH_title);color:#94402a}
p{margin:5px 0}
div{border-top:1px solid #d6c5a6;padding:6px 0}
b{margin-right:6px}
summary{color:#934326;cursor:pointer}
button{padding:9px 16px;background:#18534f;border:1px solid #164742;color:white;border-radius:5px;cursor:pointer;margin-top:8px}
button:disabled{opacity:.6;cursor:wait}
</style>
