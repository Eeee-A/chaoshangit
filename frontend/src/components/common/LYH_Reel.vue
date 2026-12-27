<template>
  <div class="LYH-reel" :class="{'is-held': LYH_dragging}" tabindex="0"
    role="region" aria-roledescription="轮播" :aria-label="label"
    @dragstart.prevent @pointerdown="LYH_down" @pointermove="LYH_move" @pointerup="LYH_up"
    @pointercancel="LYH_cancel" @lostpointercapture="LYH_cancel"
    @keydown.left.prevent="LYH_select(LYH_target - 1)" @keydown.right.prevent="LYH_select(LYH_target + 1)"
    @keydown.enter.prevent="$emit('open',LYH_model)" @click.capture="LYH_click">
    <div v-for="LYH_n in LYH_frames" :key="LYH_n" class="LYH-leaf"
      :aria-hidden="LYH_index(LYH_n)!==LYH_model"
      :style="{'--shift':LYH_n-LYH_position,transform:'translate3d('+((LYH_n-LYH_position)*100)+'%,0,0)'}">
      <slot :item="items[LYH_index(LYH_n)]" :index="LYH_index(LYH_n)" />
    </div>
    <span class="sr-only" aria-live="polite">第 {{ LYH_model+1 }} 张，共 {{ items.length }} 张</span>
  </div>
</template>
<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
const LYH_props = defineProps({items:{type:Array,required:true},label:String})
const LYH_model = defineModel({type:Number,required:true})
const LYH_emit = defineEmits(['open','hold'])
const LYH_motion = matchMedia('(prefers-reduced-motion: reduce)')
const LYH_position = ref(LYH_model.value)
const LYH_dragging = ref(false)
let LYH_target = LYH_model.value, LYH_velocity=0, LYH_frame=0, LYH_last=0, LYH_drag, LYH_block=false
const LYH_count = computed(()=>LYH_props.items.length)
const LYH_index = LYH_n => (LYH_n % LYH_count.value + LYH_count.value) % LYH_count.value
const LYH_frames = computed(()=>{
  const LYH_mid = Math.round(LYH_position.value)
  return LYH_count.value>1 ? [LYH_mid-1, LYH_mid, LYH_mid+1] : LYH_count.value ? [0] : []
})
// 位置和速度在手势与弹簧之间连续，重抓时从画面当前的位置接管。
function LYH_step(LYH_now) {
  const LYH_dt = Math.min(.032, (LYH_now-LYH_last)/1000)
  LYH_last=LYH_now
  LYH_velocity += (LYH_target-LYH_position.value)*245*LYH_dt
  LYH_velocity *= Math.exp(-21*LYH_dt)
  LYH_position.value += LYH_velocity*LYH_dt
  if (LYH_motion.matches || (Math.abs(LYH_target-LYH_position.value)<.0007 && Math.abs(LYH_velocity)<.015)) {
    LYH_position.value=LYH_target
    LYH_velocity=0
    LYH_frame=0
  } else LYH_frame=requestAnimationFrame(LYH_step)
}
function LYH_select(LYH_next) {
  if (LYH_count.value<2) return
  LYH_target=LYH_next
  LYH_model.value=LYH_index(LYH_next)
  if (!LYH_frame) {
    LYH_last=performance.now()
    LYH_frame=requestAnimationFrame(LYH_step)
  }
}
watch(LYH_model,LYH_i=>{
  if (!LYH_count.value || LYH_i===LYH_index(LYH_target)) return
  const LYH_delta=LYH_i-LYH_index(LYH_target)
  LYH_select(LYH_target + (Math.abs(LYH_delta)>LYH_count.value/2 ? LYH_delta-Math.sign(LYH_delta)*LYH_count.value : LYH_delta))
})
function LYH_down(LYH_e) {
  if (!LYH_e.isPrimary || LYH_e.button!==0 || LYH_count.value<2) return
  cancelAnimationFrame(LYH_frame)
  LYH_frame=0
  LYH_block=false
  LYH_emit('hold',true)
  LYH_drag={id:LYH_e.pointerId,x:LYH_e.clientX,y:LYH_e.clientY,prev:LYH_e.clientX,t:LYH_e.timeStamp,
    width:LYH_e.currentTarget.clientWidth,p:LYH_position.value}
  LYH_e.currentTarget.setPointerCapture(LYH_e.pointerId)
}
function LYH_move(LYH_e) {
  const LYH_d=LYH_drag
  if (!LYH_d || LYH_d.id!==LYH_e.pointerId) return
  const LYH_dx=LYH_d.x-LYH_e.clientX
  if (!LYH_dragging.value && Math.abs(LYH_dx)<Math.max(5,Math.abs(LYH_d.y-LYH_e.clientY))) return
  LYH_block=LYH_dragging.value=true
  const LYH_dt=Math.max(8,LYH_e.timeStamp-LYH_d.t)
  LYH_velocity=Math.min(4,Math.max(-4,(LYH_d.prev-LYH_e.clientX)*1000/LYH_d.width/LYH_dt))
  LYH_d.prev=LYH_e.clientX
  LYH_d.t=LYH_e.timeStamp
  LYH_position.value=LYH_d.p+LYH_dx/LYH_d.width
}
function LYH_up(LYH_e) {
  if (LYH_drag?.id!==LYH_e.pointerId) return
  if (LYH_e.timeStamp-LYH_drag.t>90) LYH_velocity=0
  const LYH_start=Math.round(LYH_drag.p)
  const LYH_throw=LYH_position.value+LYH_velocity*.18
  const LYH_next=LYH_dragging.value ? Math.min(LYH_start+1,Math.max(LYH_start-1,Math.round(LYH_throw))) : LYH_target
  LYH_drag=null
  LYH_dragging.value=false
  LYH_emit('hold',false)
  LYH_select(LYH_next)
}
function LYH_cancel(LYH_e) {
  if (LYH_drag?.id!==LYH_e.pointerId) return
  LYH_drag=null
  LYH_dragging.value=false
  LYH_velocity=0
  LYH_emit('hold',false)
  LYH_select(LYH_target)
}
function LYH_click(LYH_e){
  if (LYH_block) { LYH_e.stopPropagation();LYH_block=false;return }
  LYH_emit('open',LYH_model.value)
}
onBeforeUnmount(()=>cancelAnimationFrame(LYH_frame))
</script>
<style scoped>
.LYH-reel {position:relative;overflow:hidden;isolation:isolate;touch-action:pan-y pinch-zoom;user-select:none;cursor:grab}
.LYH-reel.is-held{cursor:grabbing}
.LYH-leaf{position:absolute;inset:0;overflow:hidden}
.LYH-leaf :deep(img){pointer-events:none}
@media(prefers-reduced-motion:no-preference){
  .LYH-leaf :deep(img){translate:calc(var(--shift) * -18%) 0}
  .LYH-leaf :deep(.hero-slide-caption){translate:calc(var(--shift) * 16%) 0}
}
</style>
