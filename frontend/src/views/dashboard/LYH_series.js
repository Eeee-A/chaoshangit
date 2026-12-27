// 后端返回按时间倒序排列的多地区记录。保留记录原有时区，不用浏览器本地时区移动小时。
export function LYH_climate(LYH_records) {
  const LYH_rows = new Map()
  for (const LYH_record of LYH_records) {
    const LYH_stamp = String(LYH_record.record_time || LYH_record.time || '').replace(' ', 'T').slice(0, 13)
    if (!/^\d{4}-\d\d-\d\dT\d\d$/.test(LYH_stamp)) continue
    const LYH_at = Date.parse(LYH_stamp + ':00:00Z')
    if (!Number.isFinite(LYH_at)) continue
    const LYH_region = LYH_record.region || '未知'
    if (!LYH_rows.has(LYH_at)) LYH_rows.set(LYH_at, new Map())
    const LYH_group = LYH_rows.get(LYH_at)
    if (!LYH_group.has(LYH_region)) LYH_group.set(LYH_region, LYH_record)
  }
  if (!LYH_rows.size) return null
  const LYH_end = Math.max(...LYH_rows.keys())
  const LYH_hour = 3600000
  const LYH_first = Math.max(LYH_end - 23 * LYH_hour, Math.min(...LYH_rows.keys()))
  const LYH_hours = []
  const LYH_cities = new Set()
  for (let LYH_at = LYH_first; LYH_at <= LYH_end; LYH_at += LYH_hour) {
    const LYH_group = LYH_rows.get(LYH_at) || new Map()
    LYH_hours.push({ label: new Date(LYH_at).toISOString().slice(5, 16).replace('T', ' '), group: LYH_group })
    for (const LYH_region of LYH_group.keys()) LYH_cities.add(LYH_region)
  }
  const LYH_series = Array.from(LYH_cities, LYH_name => ({
    name: LYH_name,
    data: LYH_hours.map(({ group: LYH_group }) => {
      const LYH_rec = LYH_group.get(LYH_name)
      return LYH_rec?.temperature ?? LYH_rec?.temp ?? null
    })
  }))
  const LYH_humidity = LYH_hours.map(({ group: LYH_group }) => {
    const LYH_values = Array.from(LYH_group.values(), LYH_rec => LYH_rec.humidity ?? LYH_rec.hum)
      .filter(LYH_value => LYH_value != null && LYH_value !== '' && Number.isFinite(Number(LYH_value)))
    return LYH_values.length ? Math.round(LYH_values.reduce((LYH_sum, LYH_n) => LYH_sum + Number(LYH_n), 0) / LYH_values.length) : null
  })
  return { times: LYH_hours.map(LYH_h => LYH_h.label), series: LYH_series, humidity: LYH_humidity }
}

// SQL 按日聚合，有发帖或咨询的日期才会返回。
export function LYH_activityWeek(LYH_records, LYH_now = Date.now()) {
  const LYH_today = new Date(LYH_now + 8 * 3600000).toISOString().slice(0, 10)
  const LYH_end = Date.parse(LYH_today + 'T00:00:00Z')
  return Array.from({ length: 7 }, (_, LYH_i) => {
    const LYH_date = new Date(LYH_end - (6 - LYH_i) * 86400000).toISOString().slice(0, 10)
    return LYH_records.find(LYH_item => LYH_item.date === LYH_date) || { date: LYH_date, posts: 0, chats: 0 }
  })
}
