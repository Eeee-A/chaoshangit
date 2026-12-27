import { LYH_nights } from '../utils/LYH_overnight.js'

// 直接排版已选方案，避免截到折叠的日期、操作按钮或未选方案。
function LYH_printItinerary(LYH_plan, LYH_origin) {
  if (!LYH_plan?.days?.length) throw new Error('没有可导出的行程')
  const LYH_sheet = document.createElement('canvas')
  const LYH_ctx = LYH_sheet.getContext('2d')
  const LYH_ink = '#173e3a', LYH_red = '#a13f29', LYH_gray = '#486461'
  const LYH_lines = []
  let LYH_y = 60
  // 先按实际字体测量，换行后再设置画布高度。
  function LYH_write(LYH_text, LYH_size, LYH_color, LYH_left = 60, LYH_weight = 400) {
    const LYH_font = LYH_weight + ' ' + LYH_size + 'px "Microsoft YaHei", "PingFang SC", sans-serif'
    LYH_ctx.font = LYH_font
    let LYH_line = ''
    for (const LYH_char of String(LYH_text) + '\n') {
      if (LYH_char === '\n' || LYH_ctx.measureText(LYH_line + LYH_char).width > 1020 - LYH_left) {
        LYH_lines.push([LYH_font, LYH_color, LYH_line, LYH_left, LYH_y])
        LYH_y += Math.ceil(LYH_size * 1.55)
        LYH_line = ''
      }
      if (LYH_char !== '\n') LYH_line += LYH_char
    }
  }
  LYH_write('嶺 海 潮 韵     /     旅 行 志', 26, LYH_red, 60, 700)
  LYH_y += 12
  LYH_write(LYH_plan.title || LYH_plan.theme || '潮汕行程', 46, LYH_ink, 60, 700)
  LYH_write([LYH_origin && (LYH_origin + '出发'), LYH_plan.days.length + ' 天行程'].filter(Boolean).join('   ·   '), 27, LYH_gray)
  const LYH_stays = LYH_nights(LYH_plan)
  const LYH_dividers = []
  for (const LYH_day of LYH_plan.days) {
    LYH_dividers.push(LYH_y + 25)
    LYH_y += 52
    LYH_write('第 ' + LYH_day.day + ' 天     ' + (LYH_day.title || ''), 36, LYH_red, 60, 700)
    const LYH_times = LYH_plan.LYH_schedule?.rows?.find(LYH_row => LYH_row.day === LYH_day.day)
    if (LYH_times?.leave) LYH_write(LYH_times.leave + ' 从住宿地出发', 25, LYH_gray)
    for (const LYH_act of LYH_day.activities || []) {
      LYH_y += 16
      const LYH_start = LYH_y
      LYH_write(LYH_act.time || '待定', 29, LYH_red, 60, 600)
      LYH_y = LYH_start
      LYH_write(LYH_act.name || '自由安排', 30, LYH_ink, 203, 600)
      if (LYH_act.description) LYH_write(LYH_act.description, 24, LYH_gray, 203)
    }
    const LYH_stay = LYH_stays.find(LYH_night => LYH_night.day === LYH_day.day)
    if (LYH_stay) {
      LYH_y += 20
      LYH_write('住宿   ' + (LYH_stay.hotel?.name || LYH_stay.issue) +
        (LYH_times?.checkin ? '   ·   预计 ' + LYH_times.checkin + ' 到店' : ''), 26, LYH_ink, 60, 600)
    }
  }
  LYH_dividers.push(LYH_y + 25)
  LYH_y += 48
  LYH_write(LYH_plan.LYH_timing_status || '行程仅供参考，出行前请核实开放时间和路况。', 23, LYH_gray)
  // 控制长行程画布尺寸和内存开销。
  const LYH_scale = Math.min(1, 16000 / (LYH_y + 50))
  LYH_sheet.width = Math.ceil(1080 * LYH_scale)
  LYH_sheet.height = Math.ceil((LYH_y + 50) * LYH_scale)
  LYH_ctx.scale(LYH_scale, LYH_scale)
  LYH_ctx.fillStyle = '#fffaf0'
  LYH_ctx.fillRect(0, 0, 1081, LYH_y + 52)
  LYH_ctx.fillStyle = LYH_ink
  LYH_ctx.fillRect(0, 0, 1081, 16)
  LYH_ctx.fillStyle = '#d7cbb5'
  for (const LYH_top of LYH_dividers) LYH_ctx.fillRect(60, LYH_top, 960, 2)
  LYH_ctx.textBaseline = 'top'
  for (const [LYH_font, LYH_color, LYH_line, LYH_left, LYH_top] of LYH_lines) {
    LYH_ctx.font = LYH_font
    LYH_ctx.fillStyle = LYH_color
    LYH_ctx.fillText(LYH_line, LYH_left, LYH_top)
  }
  return LYH_sheet
}

export async function exportTripWithMap(mapContainerRef, LYH_plan, filename = '潮汕行程方案.png', LYH_origin = '') {
  const LYH_page = LYH_printItinerary(LYH_plan, LYH_origin)
  let LYH_output = LYH_page
  try {
    const LYH_map = mapContainerRef?.getMapCanvas?.()
    if (LYH_map?.width && LYH_map.height) {
      const LYH_combined = document.createElement('canvas')
      LYH_combined.width = LYH_page.width
      const LYH_height = Math.round(LYH_page.width * LYH_map.height / LYH_map.width)
      LYH_combined.height = LYH_page.height + LYH_height
      const LYH_ctx = LYH_combined.getContext('2d')
      LYH_ctx.drawImage(LYH_map, 0, 0, LYH_page.width, LYH_height)
      LYH_ctx.getImageData(0, 0, 1, 1) // 跨域画布不可读时，仅导出路书。
      LYH_ctx.drawImage(LYH_page, 0, LYH_height)
      LYH_output = LYH_combined
    }
  } catch { /* 地图不可用时仍保留完整行程。 */ }
  const LYH_png = await new Promise(LYH_resolve => LYH_output.toBlob(LYH_resolve, 'image/png'))
  if (!LYH_png?.size) throw new Error('行程长图生成失败')
  const LYH_link = document.createElement('a')
  LYH_link.download = filename
  LYH_link.href = URL.createObjectURL(LYH_png)
  document.body.appendChild(LYH_link)
  try { LYH_link.click() } finally {
    LYH_link.remove()
    setTimeout(() => URL.revokeObjectURL(LYH_link.href), 30000)
  }
}


/**
 * 导出行程为纯文本格式。
 *
 * @param {object} plan  行程方案对象
 * @returns {string}
 */
export function planToText(plan) {
  const lines = []
  lines.push(`【${plan.title || plan.theme || '行程方案'}】`)
  if (plan.summary) lines.push(plan.summary)

  // 交通
  if (plan.transport) {
    const t = plan.transport
    lines.push('\n交通方案：')
    if (t.to) lines.push(`  去程：${t.to.route} · ${t.to.duration} · ${plan.LYH_budget_check ? '票价待核' : '¥' + t.to.cost + '/人'}`)
    if (t.return) lines.push(`  返程：${t.return.route} · ${t.return.duration} · ${plan.LYH_budget_check ? '票价待核' : '¥' + t.return.cost + '/人'}`)
  }

  // 每日行程
  if (plan.days?.length) {
    for (const day of plan.days) {
      lines.push(`\nDay ${day.day} · ${day.title}`)
      for (const act of (day.activities || [])) {
        lines.push(`  ${act.time} ${act.name} [${act.type}] ${act.cost || ''}`)
        if (act.description) lines.push(`    ${act.description}`)
      }
    }
  }

  // 费用
  if (plan.LYH_budget_check) {
    const LYH_check = plan.LYH_budget_check
    lines.push(`\n费用核对（${LYH_check.unit === 'group' ? '全团' : '每人'}）`)
    if (LYH_check.limit) lines.push(`预算 ¥${LYH_check.limit}`)
    lines.push(`参考费用 ¥${LYH_check.reference} · 另有估算费用 ¥${LYH_check.estimated}`)
    lines.push(`${LYH_check.status} · 待核 ${LYH_check.pending.join('、')}`)
  }
  if (plan.estimated_cost) {
    const c = plan.estimated_cost
    lines.push('\n预估费用（每人）：')
    if (c.transport) lines.push(`  交通：¥${c.transport}`)
    if (c.hotel) lines.push(`  住宿：¥${c.hotel}`)
    if (c.food) lines.push(`  餐饮：¥${c.food}`)
    if (c.tickets) lines.push(`  门票：¥${c.tickets}`)
    lines.push(`  合计：¥${c.total}`)
  }

  // 贴士
  if (plan.tips?.length) {
    lines.push('\n出行贴士：')
    plan.tips.forEach(t => lines.push(`  • ${t}`))
  }

  return lines.join('\n')
}
