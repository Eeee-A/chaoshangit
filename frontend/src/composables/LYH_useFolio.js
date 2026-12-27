import { LYH_useTracks } from './LYH_useTracks.js'
import { onMounted, onBeforeUnmount } from 'vue'

// 只观察正文里的内容块，避免地图瓦片、聊天流和表格单元格重复触发入场。
export function LYH_useFolio() {
  LYH_useTracks()
  const LYH_titles = '.LYH_mast h1,.detail-content h1,.home-page .section-title,.dashboard-section h2,.atlas-book-title h1,.post-full h1,.auth-header h2,.chat-welcome h2'
  const LYH_selector = LYH_titles + ',' + '.cat-card,.food-card,.heritage-card,.spot-card,.post-card,.result-card,.event-card,.stat-card,.atlas-card,.journey-section-copy,.journey-section-photo,.auth-card,.zone-content,.trip-hero,.tab-panel,.form-card,.chat-welcome,.LYH-road-note details,.folio-time-row,.post-full,.messages-container,.hero-content,.hero-carousel,.detail-content,.info-section,.el-result'
  const LYH_seen = new WeakSet()
  let LYH_intersection, LYH_mutations, LYH_root, LYH_frame
  const LYH_reduce = window.matchMedia('(prefers-reduced-motion: reduce)')
  const LYH_bounces = new WeakMap()
  let LYH_held
  function LYH_target(LYH_event) {
    if (LYH_reduce.matches) return
    const LYH_el = LYH_event.target.closest?.('button,a[href],[role=button],[role=tab],summary,.pref-card,.el-radio-button__inner')
    if (LYH_el?.closest('#chaoshan-app.journey-ui') && !LYH_el.closest('.amap-container,:disabled,[aria-disabled=true]') && LYH_el.animate) return LYH_el
  }
  function LYH_play(LYH_el, LYH_frames, LYH_options) {
    LYH_bounces.get(LYH_el)?.cancel()
    LYH_bounces.set(LYH_el, LYH_el.animate(LYH_frames,LYH_options))
  }
  function LYH_press(LYH_event) {
    if (!LYH_event.isPrimary || LYH_event.button !== 0) return
    const LYH_el = LYH_target(LYH_event)
    if (!LYH_el) return
    LYH_release()
    LYH_held = LYH_el
    LYH_play(LYH_el,[{scale:'1'},{scale:LYH_el.offsetWidth>190?'.985':'.952'}],
      {duration:100,easing:'cubic-bezier(.18,.8,.25,1)',fill:'forwards'})
  }
  function LYH_release(LYH_event) {
    const LYH_el = LYH_held
    if (!LYH_el) return
    LYH_held = null
    if (!LYH_el.isConnected || LYH_reduce.matches || LYH_event?.type !== 'pointerup') {
      LYH_bounces.get(LYH_el)?.cancel()
      return
    }
    const LYH_now = parseFloat(getComputedStyle(LYH_el).scale) || 1
    const LYH_amount = LYH_el.offsetWidth>190 ? .009 : .023
    LYH_play(LYH_el,[LYH_now,1+LYH_amount,1-LYH_amount*.24,1].map((LYH_scale,LYH_i)=>({
      scale:String(LYH_scale),offset:[0,.34,.69,1][LYH_i],easing:LYH_i?'ease-in-out':'ease-out'
    })),{duration:350})
  }
  function LYH_bounce(LYH_event) {
    if (LYH_event.detail !== 0) return
    const LYH_el = LYH_target(LYH_event)
    if (LYH_el) LYH_play(LYH_el,{scale:['1','.982','1.009','1']},{duration:320,easing:'ease-out'})
  }
  const LYH_sparks = new Set()
  function LYH_spark(LYH_event) {
    const LYH_el = LYH_target(LYH_event)
    if (!LYH_el?.matches('.generate-btn,.LYH_chapters button,.folio-days button,.rs-btn,.LYH_kinds button,.LYH_mealBook button,.LYH_anchors a,.journey-home-primary,.journey-home-secondary,.hero-tag,.tea-pill,.LYH_plot button,.LYH_bars button,.atlas-create-btn,.LYH_roadTable button')) return
    const LYH_rect = LYH_el.getBoundingClientRect()
    const LYH_x = LYH_event.detail ? LYH_event.clientX : LYH_rect.left + LYH_rect.width/2
    const LYH_y = LYH_event.detail ? LYH_event.clientY : LYH_rect.top + LYH_rect.height/2
    // 朱砂、泥金两色短线，瞬时绘制，避免常驻全屏画布。
    const LYH_ring = document.createElement('span')
    LYH_ring.setAttribute('aria-hidden', 'true')
    LYH_ring.style.cssText = 'position:fixed;z-index:3100;pointer-events:none;left:'+LYH_x+'px;top:'+LYH_y+'px'
    if (LYH_sparks.size >= 3) LYH_sparks.values().next().value.remove()
    LYH_sparks.add(LYH_ring)
    document.body.append(LYH_ring)
    for (let LYH_i=0; LYH_i<8; LYH_i++) {
      const LYH_line = document.createElement('i')
      LYH_line.style.cssText = 'position:absolute;left:-4px;top:-1px;border-radius:50%;width:9px;height:2px;background:' + (LYH_i%2?'#b54329':'#ce9a42')
      LYH_ring.append(LYH_line)
      const LYH_turn = 'rotate('+(LYH_i*45+16)+'deg) translateX('
      const LYH_motion = LYH_line.animate([
        {transform:LYH_turn+'6px) scaleX(.35)',opacity:.6},
        {transform:LYH_turn+'19px) scaleX(1)',opacity:1,offset:.33},
        {transform:LYH_turn+(LYH_i%2?31:38)+'px) scaleX(.2)',opacity:0}
      ],{duration:445,easing:'cubic-bezier(.2,.75,.38,1)'})
      if (!LYH_i) LYH_motion.onfinish=LYH_motion.oncancel=()=>{LYH_ring.remove(); LYH_sparks.delete(LYH_ring)}
    }
  }
  function LYH_bind(LYH_method) {
    const LYH_shell = LYH_root.parentElement
    LYH_shell?.[LYH_method]('pointerdown',LYH_press,true)
    LYH_shell?.[LYH_method]('click',LYH_bounce,true)
    LYH_shell?.[LYH_method]('click',LYH_spark,true)
    for (const LYH_type of ['pointerup','pointercancel','blur']) window[LYH_method](LYH_type,LYH_release,LYH_type !== 'blur')
  }
  function LYH_observe(LYH_node) {
    if (LYH_node.nodeType !== 1 || LYH_node.closest('.map-container,.amap-container,.el-table')) return
    if (LYH_node.matches(LYH_selector)) LYH_intersection.observe(LYH_node)
    for (const LYH_child of LYH_node.querySelectorAll(LYH_selector)) LYH_intersection.observe(LYH_child)
  }
  function LYH_pointer(LYH_event) {
    if (LYH_reduce.matches || LYH_event.pointerType !== 'mouse') return
    const LYH_card = LYH_event.target.closest('.cat-card,.food-card,.spot-card,.heritage-card,.event-card,.result-card,.post-card,.stat-card')
    if (!LYH_card) return
    cancelAnimationFrame(LYH_frame)
    LYH_frame = requestAnimationFrame(() => {
      if (!LYH_card.isConnected) return
      const LYH_rect = LYH_card.getBoundingClientRect()
      LYH_card.style.setProperty('--fx', LYH_event.clientX - LYH_rect.left + 'px')
      LYH_card.style.setProperty('--fy', LYH_event.clientY - LYH_rect.top + 'px')
      const LYH_grid=LYH_card.closest('.category-grid')
      if (LYH_grid) {
        const LYH_area=LYH_grid.getBoundingClientRect()
        LYH_grid.style.setProperty('--LYH_lightX',LYH_event.clientX-LYH_area.left+'px')
        LYH_grid.style.setProperty('--LYH_lightY',LYH_event.clientY-LYH_area.top+'px')
      }
    })
  }
  onMounted(() => {
    LYH_root = document.querySelector('#chaoshan-app > main')
    if (!LYH_root || !window.IntersectionObserver) return
    LYH_intersection = new IntersectionObserver(LYH_entries => {
      let LYH_order = 0
      for (const LYH_item of LYH_entries) {
        if (!LYH_item.isIntersecting) continue
        const LYH_el = LYH_item.target
        LYH_intersection.unobserve(LYH_el)
        if (!LYH_el.closest('#chaoshan-app.journey-ui') || LYH_seen.has(LYH_el) || LYH_reduce.matches || !LYH_el.animate) continue
        LYH_seen.add(LYH_el)
        const LYH_dir = LYH_item.boundingClientRect.bottom < innerHeight * .35 ? -1 : 1
        const LYH_title = LYH_el.matches(LYH_titles)
        const LYH_frames = LYH_title
          ? [{opacity:.35,filter:'blur(3px)',translate:'0 7px'},{opacity:1,filter:'blur(0px)',translate:'0 0'}]
          : [{opacity:.48,translate:'0 '+(LYH_dir*15)+'px'}, {opacity:1,translate:'0 '+(-LYH_dir*1.3)+'px',offset:.72}, {opacity:1,translate:'0 0'}]
        LYH_el.animate(LYH_frames, {duration:LYH_title?510:470,delay:LYH_title?0:Math.min(5,LYH_order++)*48,
          easing:'cubic-bezier(.21,.8,.27,1)',fill:'backwards'})
      }
    })
    LYH_observe(LYH_root)
    LYH_mutations = new MutationObserver(LYH_records => {
      for (const LYH_record of LYH_records) {
        if (LYH_record.target.closest?.('.map-main,.result-map')) continue
        if (LYH_record.target.closest?.('.amap-container,.map-container,.el-table')) continue
        LYH_record.removedNodes.forEach(LYH_node => {
          if (LYH_node.nodeType !== 1) return
          LYH_intersection.unobserve(LYH_node)
          for (const LYH_child of LYH_node.querySelectorAll(LYH_selector)) LYH_intersection.unobserve(LYH_child)
        })
        LYH_record.addedNodes.forEach(LYH_observe)
      }
    })
    LYH_mutations.observe(LYH_root,{childList:true,subtree:true})
    LYH_bind('addEventListener')
    LYH_root.addEventListener('pointermove',LYH_pointer,{passive:true})
  })
  onBeforeUnmount(() => {
    if (LYH_root) LYH_bind('removeEventListener')
    LYH_release()
    LYH_sparks.forEach(LYH_ring=>LYH_ring.remove())
    LYH_sparks.clear()
    LYH_intersection?.disconnect()
    LYH_mutations?.disconnect()
    LYH_root?.removeEventListener('pointermove',LYH_pointer)
    cancelAnimationFrame(LYH_frame)
  })
}
