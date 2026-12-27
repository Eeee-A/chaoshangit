// 只在移动或缩放结束时更新候选集。按实测屏幕矩形避让，不移动地理锚点。
export function LYH_chooseLabels(LYH_items, LYH_fixed, LYH_gap = 6) {
  const LYH_kept = new Set()
  const LYH_taken = [...LYH_fixed]
  for (const LYH_item of [...LYH_items].sort((LYH_a, LYH_b) => LYH_b.rank - LYH_a.rank || LYH_a.order - LYH_b.order)) {
    const LYH_r = LYH_item.rect
    if (LYH_taken.some(LYH_b => LYH_r.left < LYH_b.right + LYH_gap && LYH_r.right + LYH_gap > LYH_b.left &&
        LYH_r.top < LYH_b.bottom + LYH_gap && LYH_r.bottom + LYH_gap > LYH_b.top)) continue
    LYH_taken.push(LYH_r)
    LYH_kept.add(LYH_item.el)
  }
  return LYH_kept
}

export function LYH_layoutAtlas(LYH_map, LYH_root, LYH_places, LYH_create, LYH_portraits) {
  const LYH_main = LYH_root.closest('.map-main')
  const LYH_active = new Map()
  const LYH_events = ['zoomend','moveend','resize','complete']
  let LYH_frame = 0, LYH_timer = 0, LYH_closed = false
  function LYH_measure() {
    if (LYH_closed || !LYH_main) return
    const LYH_bounds = LYH_root.getBoundingClientRect()
    const LYH_controls = [...LYH_main.querySelectorAll('.route-switcher,.folio-days,.atlas-map-key,.map-stats-bar,.map-search-wrapper,.amap-toolbar,.atlas-discovery-toggle')]
      .map(LYH_el => LYH_el.getBoundingClientRect()).filter(LYH_box => LYH_box.width > 0)
    const LYH_items = []
    const LYH_nodes = [...LYH_root.querySelectorAll('.atlas-landmark,.atlas-route-stop > span')]
    for (const LYH_el of LYH_nodes) {
      const LYH_boxes = [LYH_el, ...LYH_el.children].map(LYH_node => LYH_node.getBoundingClientRect())
      const LYH_rect = {
        width: LYH_boxes[0].width,
        left: Math.min(...LYH_boxes.map(LYH_b => LYH_b.left)),
        right: Math.max(...LYH_boxes.map(LYH_b => LYH_b.right)),
        top: Math.min(...LYH_boxes.map(LYH_b => LYH_b.top)),
        bottom: Math.max(...LYH_boxes.map(LYH_b => LYH_b.bottom)),
      }
      if (!LYH_rect.width || LYH_rect.left < LYH_bounds.left + 3 || LYH_rect.right > LYH_bounds.right - 3 ||
          LYH_rect.top < LYH_bounds.top + 3 || LYH_rect.bottom > LYH_bounds.bottom - 3) continue
      const LYH_stop = LYH_el.parentElement.matches('.atlas-route-stop')
      if (LYH_stop && (LYH_main.matches('.atlas-comparing') || LYH_el.parentElement.dataset.muted === 'true' ||
          LYH_map.getZoom() < 11 && !LYH_el.parentElement.matches('.atlas-origin'))) continue
      const LYH_rank = LYH_stop ? (LYH_el.parentElement.matches('.atlas-origin') ? 120 : 100) : +LYH_el.dataset.rank
      LYH_items.push({ el: LYH_el, rank: LYH_rank, rect: LYH_rect, order: +LYH_el.dataset.order || 0 })
    }
    const LYH_keep = LYH_chooseLabels(LYH_items, LYH_controls, LYH_map.getZoom() >= 16 ? 5 : LYH_map.getZoom() < 14 ? 32 : 10)
    for (const LYH_el of LYH_nodes) LYH_el.classList.toggle('atlas-crowded', !LYH_keep.has(LYH_el))
  }
  function LYH_schedule() {
    if (LYH_closed || LYH_frame) return
    LYH_frame = requestAnimationFrame(() => { LYH_frame = 0; LYH_measure() })
  }
  function LYH_refresh() {
    if (LYH_closed) return
    const LYH_zoom = LYH_map.getZoom()
    const LYH_bounds = LYH_map.getBounds()
    const LYH_next = new Set()
    LYH_places.forEach((LYH_p, LYH_order) => {
      const LYH_special = !!LYH_portraits[LYH_p.name]
      if (LYH_zoom < (LYH_special ? 10 : LYH_p.catalog ? 14 : LYH_p.minZoom)) return
      if (!LYH_bounds.contains(LYH_p.position)) return
      if (LYH_zoom < 17 && /民宿|酒店|客栈|旅馆/.test(LYH_p.name)) return
      LYH_next.add(LYH_p)
      if (LYH_active.has(LYH_p)) return
      const LYH_rank = LYH_special ? 110 : !LYH_p.catalog ? 88 : /酒店|客栈|民宿|店[）)]?$/.test(LYH_p.name) ? 10 : LYH_p.regional ? 65 : 40
      const LYH_marker = LYH_create(LYH_p, LYH_rank, LYH_order)
      LYH_active.set(LYH_p, LYH_marker)
      LYH_map.add(LYH_marker)
    })
    for (const [LYH_p, LYH_marker] of LYH_active) {
      if (LYH_next.has(LYH_p)) continue
      LYH_marker.setMap(null)
      LYH_active.delete(LYH_p)
    }
    LYH_schedule()
    clearTimeout(LYH_timer)
    LYH_timer = setTimeout(LYH_schedule, 160)
  }
  const LYH_observer = new MutationObserver(LYH_records => {
    if (LYH_records.some(LYH_r => [...LYH_r.addedNodes, ...LYH_r.removedNodes].some(LYH_el =>
      LYH_el.nodeType === 1 && (LYH_el.matches('.atlas-route-stop,.atlas-landmark,.folio-days') ||
        LYH_el.querySelector('.atlas-route-stop,.atlas-landmark'))))) LYH_schedule()
  })
  LYH_observer.observe(LYH_root, { childList:true, subtree:true })
  const LYH_mode = new MutationObserver(LYH_schedule)
  if (LYH_main) LYH_mode.observe(LYH_main, { attributes:true, attributeFilter:['class'] })
  const LYH_end = LYH_e => { if (LYH_e.target.matches('.route-switcher,.map-search-wrapper,.map-stats-bar')) LYH_schedule() }
  LYH_main?.addEventListener('transitionend', LYH_end)
  LYH_events.forEach(LYH_event => LYH_map.on(LYH_event, LYH_refresh))
  LYH_refresh()
  return () => {
    LYH_closed = true
    LYH_events.forEach(LYH_event => LYH_map.off(LYH_event, LYH_refresh))
    LYH_main?.removeEventListener('transitionend', LYH_end)
    LYH_observer.disconnect()
    LYH_mode.disconnect()
    clearTimeout(LYH_timer)
    cancelAnimationFrame(LYH_frame)
    for (const LYH_marker of LYH_active.values()) LYH_marker.setMap(null)
    LYH_active.clear()
  }
}
