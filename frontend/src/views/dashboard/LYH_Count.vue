<template><span :aria-label="String(value ?? '—')">{{ LYH_display == null ? '—' : Math.round(LYH_display).toLocaleString('zh-CN') }}</span></template>
<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
const LYH_props = defineProps({ value: Number })
const LYH_display = ref(0)
let LYH_frame
watch(() => LYH_props.value, LYH_target => {
  cancelAnimationFrame(LYH_frame)
  const LYH_from = LYH_display.value ?? 0
  if (LYH_target == null || LYH_from === LYH_target || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    LYH_display.value = LYH_target
    return
  }
  const LYH_start = performance.now()
  const LYH_tick = LYH_now => {
    const LYH_t = Math.min(1, Math.max(0, (LYH_now - LYH_start) / 540))
    LYH_display.value = LYH_from + (LYH_target - LYH_from) * (1 - (1 - LYH_t) ** 4)
    if (LYH_t < 1) LYH_frame = requestAnimationFrame(LYH_tick)
  }
  LYH_frame = requestAnimationFrame(LYH_tick)
}, { immediate: true })
onBeforeUnmount(() => cancelAnimationFrame(LYH_frame))
</script>
