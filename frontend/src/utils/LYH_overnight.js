const LYH_valid = LYH_point => [LYH_point?.lng, LYH_point?.lat].every(LYH_v =>
  LYH_v != null && Number.isFinite(+LYH_v) && +LYH_v !== 0) &&
  Math.abs(+LYH_point.lng) <= 180 && Math.abs(+LYH_point.lat) <= 90

// 只依据明确的入住夜次配对，不能按酒店数组的排列推断住处。
export function LYH_nights(LYH_plan) {
  const LYH_days = LYH_plan?.days || []
  return LYH_days.slice(0,-1).map((LYH_day, LYH_i) => {
    const LYH_after = +LYH_day.day
    const LYH_next = LYH_days[LYH_i+1]
    const LYH_options = (LYH_plan.hotels || []).filter(LYH_h =>
      Array.isArray(LYH_h.LYH_stay_after_days) && LYH_h.LYH_stay_after_days.some(LYH_d => +LYH_d === LYH_after))
    const LYH_from = LYH_day.activities?.at(-1)
    const LYH_to = LYH_next.activities?.[0]
    const LYH_hotel = LYH_options.length === 1 ? LYH_options[0] : null
    const LYH_issue = !LYH_options.length ? '未指定住宿' : !LYH_hotel ? '有多处住宿待确认' :
      !LYH_valid(LYH_hotel) ? '住宿缺少坐标' : +LYH_next.day !== LYH_after + 1 ? '日期不连续' : ''
    return {day:LYH_after, hotel:LYH_hotel, from:LYH_from, to:LYH_to, issue:LYH_issue,
      arrival:!LYH_issue && LYH_valid(LYH_from), departure:!LYH_issue && LYH_valid(LYH_to)}
  })
}

export function LYH_withStays(LYH_days, LYH_stays) {
  return LYH_days.map(LYH_day => {
    const LYH_points = [...LYH_day.activities]
    for (const LYH_stay of LYH_stays) {
      const LYH_in = LYH_stay.day === +LYH_day.day
      if (!(LYH_in ? LYH_stay.arrival : LYH_stay.day+1 === +LYH_day.day && LYH_stay.departure)) continue
      const LYH_stop = LYH_in ? LYH_points.at(-1) : LYH_points[0]
      const LYH_h = LYH_stay.hotel
      if (!LYH_stop || (+LYH_stop.lng === +LYH_h.lng && +LYH_stop.lat === +LYH_h.lat)) continue
      const LYH_anchor = {name:LYH_h.name, type:'hotel', lng:+LYH_h.lng, lat:+LYH_h.lat,
        LYH_night:LYH_stay.day, LYH_leg:LYH_in ? 'arrival' : 'departure'}
      if (LYH_in) LYH_points.push(LYH_anchor)
      else LYH_points.unshift(LYH_anchor)
    }
    return {...LYH_day, activities:LYH_points}
  })
}

// 纬度使用墨卡托投影，按控件实际占用的像素框求中心，避免手机底栏压住终点。
export function LYH_legView(LYH_path, LYH_width, LYH_height, LYH_top, LYH_bottom) {
  if (!LYH_path?.length || LYH_width < 150 || LYH_bottom - LYH_top < 90) return null
  let LYH_l = Infinity, LYH_t = Infinity, LYH_r = -Infinity, LYH_b = -Infinity
  for (const LYH_p of LYH_path) {
    const LYH_x = +(LYH_p.lng ?? LYH_p[0]) / 360
    const LYH_y = -Math.asinh(Math.tan(+(LYH_p.lat ?? LYH_p[1]) * Math.PI/180)) / (2*Math.PI)
    if (!Number.isFinite(LYH_x+LYH_y)) return null
    LYH_l = Math.min(LYH_l,LYH_x)
    LYH_r = Math.max(LYH_r,LYH_x)
    LYH_t = Math.min(LYH_t,LYH_y)
    LYH_b = Math.max(LYH_b,LYH_y)
  }
  const LYH_scale = Math.min((LYH_width - 120)/(LYH_r-LYH_l), (LYH_bottom-LYH_top)/(LYH_b-LYH_t))
  const LYH_zoom = Math.min(17, Math.floor(Math.log2(LYH_scale/256)*10)/10)
  const LYH_mid = (LYH_t+LYH_b)/2 + (LYH_height-LYH_top-LYH_bottom)/(512*2**LYH_zoom)
  return {zoom:LYH_zoom, center:[180*(LYH_l+LYH_r), Math.atan(Math.sinh(-2*Math.PI*LYH_mid))*180/Math.PI]}
}
