import { onMounted, onBeforeUnmount } from 'vue'

// 同组只绘制一条游标。改变目标时，沿用上一帧的位置和速度。
export function LYH_useTracks() {
  const LYH_motion=matchMedia('(prefers-reduced-motion: reduce)')
  const LYH_groups='.event-timeline,.folio-night-sheet,.folio-days,.nav-desktop,.filter-tabs,.folio-thumbs,.route-switcher,.folio-pace,.LYH_ranks,.LYH_kinds,.LYH_bars,.LYH_note>div,.LYH_news .type-tabs,.dashboard-page .chart-switch,.profile-sidebar .sidebar-nav'
  const LYH_verticalGroup = LYH_group => LYH_group.matches('.event-timeline,.folio-night-sheet,.LYH_ranks,.LYH_bars') ||
    (LYH_group.matches('.profile-sidebar .sidebar-nav') && !matchMedia('(max-width:760px)').matches)
  const LYH_states=new Map()
  function LYH_point(LYH_e) {
    if (LYH_motion.matches || LYH_e.pointerType==='touch') return
    const LYH_el=LYH_e.target.closest?.('a,button,.event-card,[role="tab"]')
    const LYH_group=LYH_el?.closest(LYH_groups)
    if (!LYH_group || !LYH_group.closest('#chaoshan-app.journey-ui') || LYH_el.contains(LYH_e.relatedTarget)) return
    const LYH_vertical=LYH_verticalGroup(LYH_group)
    const LYH_area=LYH_group.getBoundingClientRect()
    const LYH_box=LYH_el.getBoundingClientRect()
    const LYH_pos=LYH_vertical ? LYH_box.top-LYH_area.top+LYH_group.scrollTop : LYH_box.left-LYH_area.left+LYH_group.scrollLeft
    const LYH_size=LYH_vertical ? LYH_box.height : LYH_box.width
    const LYH_state=LYH_states.get(LYH_group) || {p:LYH_pos,v:0,last:performance.now(),frame:0}
    LYH_states.set(LYH_group,LYH_state)
    LYH_state.goal=LYH_pos
    LYH_group.dataset.track=LYH_vertical?'row':'tab'
    LYH_group.style.setProperty('--LYH_size',LYH_size+'px')
    function LYH_step(LYH_now) {
      LYH_state.frame=0
      if (!LYH_group.isConnected || !LYH_group.dataset.track) return
      const LYH_dt=Math.max(0,Math.min(.024,(LYH_now-LYH_state.last)/1000))
      LYH_state.last=LYH_now
      LYH_state.v+=(LYH_state.goal-LYH_state.p)*445*LYH_dt
      LYH_state.v*=Math.exp(-29*LYH_dt)
      LYH_state.p+=LYH_state.v*LYH_dt
      const LYH_busy=Math.abs(LYH_state.goal-LYH_state.p)>.2 || Math.abs(LYH_state.v)>2
      if(!LYH_busy) { LYH_state.p=LYH_state.goal; LYH_state.v=0 }
      LYH_group.style.setProperty('--LYH_at',LYH_state.p+'px')
      LYH_group.style.setProperty('--LYH_pull',String(1+Math.min(.65,Math.abs(LYH_state.v)/1900)))
      if(LYH_busy) LYH_state.frame=requestAnimationFrame(LYH_step)
    }
    if(!LYH_state.frame) LYH_step(performance.now())
  }
  function LYH_out(LYH_e) {
    for (const [LYH_group,LYH_s] of LYH_states) {
      if (LYH_group.isConnected && LYH_group.contains(LYH_e.relatedTarget)) continue
      cancelAnimationFrame(LYH_s.frame)
      delete LYH_group.dataset.track
      LYH_states.delete(LYH_group)
    }
  }
  function LYH_keys(LYH_e) {
    if (LYH_e.altKey || LYH_e.metaKey || LYH_e.ctrlKey) return
    const LYH_group=LYH_e.target.closest?.(LYH_groups)
    if (!LYH_group?.closest('#chaoshan-app.journey-ui') || !LYH_e.target.matches('button,.event-card,a')) return
    const LYH_vertical=LYH_verticalGroup(LYH_group)
    const LYH_delta=LYH_vertical ? {ArrowDown:1,ArrowUp:-1} : {ArrowRight:1,ArrowLeft:-1}
    const LYH_step=LYH_delta[LYH_e.key]
    if (!LYH_step && !['Home','End'].includes(LYH_e.key)) return
    const LYH_list=[...LYH_group.querySelectorAll('button:enabled,.event-card,a')].filter(LYH_item=>LYH_item.closest(LYH_groups)===LYH_group && LYH_item.offsetWidth)
    if (LYH_list.length<2) return
    LYH_e.preventDefault()
    LYH_list[LYH_e.key==='Home'?0:LYH_e.key==='End'?LYH_list.length-1:(LYH_list.indexOf(LYH_e.target)+LYH_step+LYH_list.length)%LYH_list.length].focus()
  }
  const LYH_events={pointerover:LYH_point,focusin:LYH_point,pointerout:LYH_out,focusout:LYH_out,keydown:LYH_keys}
  onMounted(()=>{for(const [LYH_type,LYH_fn] of Object.entries(LYH_events))document.addEventListener(LYH_type,LYH_fn)})
  onBeforeUnmount(()=>{
    for(const [LYH_type,LYH_fn] of Object.entries(LYH_events))document.removeEventListener(LYH_type,LYH_fn)
    LYH_out({relatedTarget:null})
  })
}
