import { LYH_nights } from './LYH_overnight.js'

function LYH_min(LYH_string) {
  const LYH_match = /^([01]?\d|2[0-3]):([0-5]\d)$/.exec(LYH_string)
  return LYH_match ? Number(LYH_match[1])*60 + Number(LYH_match[2]) : null
}
function LYH_hm(LYH_value) {
  return String(Math.floor(LYH_value/60)).padStart(2,'0')+':'+String(LYH_value%60).padStart(2,'0')
}
function LYH_length(LYH_text) {
  if (typeof LYH_text === 'number') return LYH_text
  const LYH_hours = /(\d+(?:\.\d+)?)\s*小时/.exec(LYH_text)
  const LYH_minutes = /(\d+)\s*分钟/.exec(LYH_text)
  return Math.ceil(Number(LYH_hours?.[1] || 0)*60 + Number(LYH_minutes?.[1] || 0))
}

// 没有出行日期时只用已列出的常规时段，节假日和临时闭店另作提示。
// 同一营业窗口既用于道路复算也用于食单刻度，跨午夜拆在当天两端。
export function LYH_dayWindows(LYH_ranges) {
  return LYH_ranges.flatMap(([LYH_begin,LYH_end]) => LYH_end>1440
    ? [[0,LYH_end-1440],[LYH_begin,1440]] : [[LYH_begin,LYH_end]])
    .sort((LYH_a,LYH_b)=>LYH_a[0]-LYH_b[0])
}

function LYH_windows(LYH_text, LYH_notes) {
  if (/24小时营业|全天开放/.test(LYH_text)) return [[0,1440]]
  if (/周|星期|节|月|闭|不开放/.test(LYH_text)) LYH_notes.add('按常规时段估算，出行日开放情况待核')
  const LYH_ranges = []
  for (const LYH_m of String(LYH_text || '').matchAll(/(\d{1,2}:\d{2})\s*[-–—~至]\s*(\d{1,2}:\d{2})/g)) {
    const LYH_a = LYH_min(LYH_m[1]), LYH_b = LYH_m[2] === '24:00' ? 1440 : LYH_min(LYH_m[2])
    if (LYH_a !== null && LYH_b !== null && LYH_a!==LYH_b) LYH_ranges.push([LYH_a,LYH_b > LYH_a ? LYH_b : 1440+LYH_b])
  }
  if (!LYH_ranges.length) {
    LYH_notes.add('部分营业时间待核')
    return [[0,1440]]
  }
  return LYH_dayWindows(LYH_ranges)
}

const LYH_periods = {上午:[0,720],下午:[720,1080],晚上:[1080,1440]}
function LYH_afterBreak(LYH_at, LYH_duration, LYH_free) {
  for (const [LYH_from, LYH_until] of LYH_free) {
    if (LYH_at < LYH_until && LYH_at + LYH_duration > LYH_from) LYH_at = LYH_until
  }
  return LYH_at
}
function LYH_fit(LYH_start, LYH_duration, LYH_info, LYH_free, LYH_notes) {
  const LYH_hours = LYH_info?.hours || ''
  const LYH_last = LYH_info?.LYH_last_entry ?? LYH_min(/(?:最晚进入|停止入场|停止入园)\s*(\d{1,2}:\d{2})/.exec(LYH_hours)?.[1])
  const LYH_saved = LYH_info?.LYH_windows
  const LYH_ranges = Array.isArray(LYH_saved)
    ? LYH_dayWindows(LYH_saved)
    : LYH_windows(LYH_hours,LYH_notes)
  if (/周|星期|节|月|闭|不开放/.test(LYH_hours)) LYH_notes.add('按常规时段估算，出行日开放情况待核')
  for (const [LYH_from, LYH_to] of LYH_ranges) {
    const LYH_t = LYH_afterBreak(Math.max(LYH_start,LYH_from),LYH_duration,LYH_free)
    if (LYH_t+LYH_duration <= LYH_to && (LYH_last === null || LYH_t <= LYH_last)) return LYH_t
  }
  return null
}

export function LYH_schedule(LYH_plan, LYH_routes, LYH_start = '08:00', LYH_buffer = 15, LYH_restHours = 9) {
  const LYH_req = LYH_plan.LYH_requirements || {}
  const LYH_stays = LYH_nights(LYH_plan)
  const LYH_notes = new Set()
  const LYH_limit = LYH_min(LYH_req.LYH_last_return)
  const LYH_rows = []
  let LYH_checkin = null
  const LYH_days = LYH_plan.days.map((LYH_day, LYH_index) => {
    const LYH_acts = LYH_day.activities || []
    const LYH_route = LYH_routes?.find(LYH_r => LYH_r.day === LYH_day.day)
    const LYH_legs = LYH_route?.LYH_minutes || []
    const LYH_prev = LYH_stays[LYH_index-1]
    const LYH_next = LYH_stays[LYH_index]
    const LYH_depart = LYH_route?.waypoints?.[0]?.LYH_leg === 'departure'
    const LYH_arrive = LYH_route?.waypoints?.at(-1)?.LYH_leg === 'arrival'
    const LYH_offset = Number(LYH_depart)
    const LYH_free = (LYH_req.LYH_free_periods || []).filter(LYH_p => +LYH_p.day === +LYH_day.day)
      .map(LYH_p => LYH_periods[LYH_p.period]).filter(Boolean).sort((LYH_a,LYH_b)=>LYH_a[0]-LYH_b[0])
    const LYH_row = {day:LYH_day.day, changes:[], minutes:[...LYH_legs], hotel:LYH_prev?.hotel?.name}
    LYH_rows.push(LYH_row)
    const LYH_unknownRest = LYH_prev && LYH_checkin === null
    const LYH_rest = LYH_checkin === null ? 0 : LYH_checkin + LYH_restHours*60 - 1440
    LYH_checkin = null
    function LYH_conflict(LYH_problem) {
      LYH_row.issue = LYH_problem
      LYH_row.changes = []
      return LYH_day
    }
    if (!LYH_acts.length || !LYH_route || LYH_acts.length + LYH_offset + Number(LYH_arrive) !== LYH_route.waypoints.length)
      return LYH_conflict('活动或坐标不全，请核对当天交通')
    if (LYH_prev && !LYH_prev.departure) return LYH_conflict(LYH_prev.issue || '次晨出发位置待核')
    if (LYH_unknownRest) LYH_notes.add('前晚到店时间待核，无法确认休息时长')
    if (LYH_legs.length !== LYH_route.waypoints.length-1 || LYH_legs.some(LYH_t => !Number.isFinite(LYH_t)))
      return LYH_conflict('部分车程不可用，请核对当天时间')
    let LYH_ready = 0
    if (LYH_prev) {
      const LYH_ride = LYH_depart ? LYH_legs[0] : 0
      const LYH_transfer = LYH_ride + (LYH_depart ? LYH_buffer : 0)
      const LYH_base = Math.max(LYH_min(LYH_start) ?? 480, LYH_rest, (LYH_min(LYH_acts[0].time) ?? 0)-LYH_transfer)
      const LYH_leave = LYH_afterBreak(LYH_base,LYH_transfer,LYH_free)
      LYH_ready = LYH_leave + LYH_transfer
      Object.assign(LYH_row,{leave:LYH_hm(LYH_leave),ride:LYH_ride,buffer:LYH_transfer-LYH_ride})
    }
    const LYH_new = []
    for (const [LYH_i,LYH_a] of LYH_acts.entries()) {
      const LYH_old = LYH_min(LYH_a.time)
      const LYH_len = LYH_length(LYH_a.duration)
      if (LYH_old === null || !(LYH_len > 0)) return LYH_conflict(LYH_a.name+'的时间或停留时长待核')
      const LYH_drive = LYH_i ? LYH_legs[LYH_i-1+LYH_offset] : 0
      const LYH_earliest = Math.max(LYH_old, LYH_afterBreak(LYH_ready,LYH_drive,LYH_free) + LYH_drive)
      const LYH_slot = LYH_fit(LYH_earliest, LYH_len, LYH_a.LYH_place_info, LYH_free, LYH_notes)
      if (LYH_slot === null) return LYH_conflict(LYH_a.name+'在营业或可用时段内放不下，请调整安排')
      if (LYH_slot !== LYH_old && (LYH_plan.LYH_locked_activities || []).some(LYH_l =>
        +LYH_l.LYH_day === +LYH_day.day && (LYH_l.LYH_place_id ? LYH_l.LYH_place_id === LYH_a.LYH_place_id : LYH_l.LYH_time === LYH_a.time)))
        return LYH_conflict(LYH_a.name+'锁定在 '+LYH_a.time+'，最早可到 '+LYH_hm(LYH_slot))
      if (LYH_slot !== LYH_old) LYH_row.changes.push({name:LYH_a.name,from:LYH_a.time,to:LYH_hm(LYH_slot)})
      LYH_new.push({...LYH_a,time:LYH_hm(LYH_slot)})
      LYH_ready = LYH_slot + LYH_len
    }
    const LYH_back = LYH_arrive ? LYH_legs.at(-1) : 0
    const LYH_end = LYH_afterBreak(LYH_ready,LYH_back,LYH_free) + LYH_back
    if (LYH_end >= 1440 || (LYH_limit !== null && LYH_end > LYH_limit)) return LYH_conflict('当天结束时间超过返程限制，需调整末站')
    if (LYH_next?.arrival) {
      LYH_checkin = LYH_end
      LYH_row.checkin = LYH_hm(LYH_end)
    }
    if (LYH_next && !LYH_next.arrival) LYH_notes.add('部分住宿转场待核')
    LYH_row.first = LYH_new[0].time
    return {...LYH_day, activities:LYH_new}
  })
  const LYH_conflicts = LYH_rows.filter(LYH_r => LYH_r.issue).length
  const LYH_changed = LYH_rows.reduce((LYH_sum,LYH_r)=>LYH_sum+LYH_r.changes.length,0)
  return {...LYH_plan,days:LYH_days,LYH_schedule:{start:LYH_start,buffer:LYH_buffer,rest:LYH_restHours,rows:LYH_rows,changed:LYH_changed,conflicts:LYH_conflicts},
    LYH_timing_status:[LYH_conflicts ? '有 '+LYH_conflicts+' 天待调整，已保留当日原时间' : '已按高德驾车参考时间核对',...LYH_notes].join(' · ')}
}

// 旧版仅保存次晨时长。沿用原排程下限，路况好转也不擅自提前已约定的游览。
export function LYH_reviewRoads(LYH_plan, LYH_routes) {
  const LYH_before = LYH_plan?.LYH_schedule
  if (!LYH_before?.rows?.length || !LYH_routes?.length || (LYH_plan.days.length > 1 && !LYH_min(LYH_before.start) && LYH_before.start !== '00:00'))
    return {issue:'缺少出发偏好或道路数据，暂用原路书'}
  const LYH_next = LYH_schedule(LYH_plan, LYH_routes, LYH_before.start, LYH_before.buffer ?? 15, LYH_before.rest ?? 9)
  const LYH_changes = []
  const LYH_issues = []
  for (const LYH_row of LYH_next.LYH_schedule.rows) {
    const LYH_old = LYH_before.rows.find(LYH_r => LYH_r.day === LYH_row.day)
    if (!LYH_old || LYH_row.issue) {
      LYH_issues.push('第'+LYH_row.day+'天 · '+(LYH_row.issue || '缺少原路书'))
      continue
    }
    const LYH_diff = []
    for (const [LYH_k,LYH_label] of [['ride','车程'],['leave','出发'],['first','首站'],['checkin','入住']]) {
      if (LYH_old[LYH_k] !== LYH_row[LYH_k] && LYH_row[LYH_k] != null)
        LYH_diff.push(LYH_label+' '+(LYH_old[LYH_k] ?? '待核')+' → '+LYH_row[LYH_k]+(LYH_k==='ride'?' 分钟':''))
    }
    const LYH_driveChanged = LYH_old.minutes && JSON.stringify(LYH_old.minutes) !== JSON.stringify(LYH_row.minutes)
    if (LYH_driveChanged && !LYH_diff.length) LYH_diff.push('站间车程有变化')
    if (LYH_diff.length || LYH_row.changes.length)
      LYH_changes.push({day:LYH_row.day,summary:LYH_diff.join(' · '),stops:LYH_row.changes})
  }
  if (LYH_issues.length) return {issue:LYH_issues.join('；'), changes:LYH_changes}
  if (!LYH_changes.length) return null
  return {plan:LYH_next,changes:LYH_changes}
}
