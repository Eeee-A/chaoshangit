// 同源窗口只交换本轮道路数据，路书、账号与位置均不落盘。服务端节流只收到空请求。
export function LYH_coordinator(LYH_locks, LYH_channel, LYH_now = Date.now) {
  const LYH_recent = new Map()
  const LYH_keep = (LYH_entry) => {
    if (!LYH_entry?.road?.path?.length || !Number.isFinite(LYH_entry.at)) return
    LYH_recent.set(LYH_entry.key,LYH_entry)
    if (LYH_recent.size > 96) LYH_recent.delete(LYH_recent.keys().next().value)
  }
  if (LYH_channel) LYH_channel.onmessage = LYH_event => LYH_keep(LYH_event.data)
  return async function LYH_share(LYH_key,LYH_request,LYH_valid) {
    if (!LYH_locks || !LYH_channel) return LYH_valid() ? LYH_request() : null
    return LYH_locks.request('LYH_road_v9_'+LYH_key,async () => {
      if (!LYH_valid()) return null
      const LYH_entry = LYH_recent.get(LYH_key)
      if (LYH_entry && LYH_now()-LYH_entry.at < 30000) { LYH_trace('local-peer'); return LYH_entry.road }
      const LYH_road = await LYH_request()
      if (LYH_road?.path?.length && LYH_valid()) {
        const LYH_message = {key:LYH_key,road:LYH_road,at:LYH_now()}
        // 只复用其他窗口的结果，同一页重开仍取新值。
        try { LYH_channel.postMessage(LYH_message) } catch { return LYH_road }
        await new Promise(LYH_done => setTimeout(LYH_done,24))
      }
      return LYH_road
    })
  }
}
const LYH_browser = typeof window !== 'undefined'
let LYH_channel = null
try {
  if (LYH_browser && navigator.locks && window.BroadcastChannel)
    LYH_channel = new BroadcastChannel('LYH_driving_v9')
} catch { /* 私密环境仍有入口排队 */ }
export const LYH_shareRoad = LYH_coordinator(LYH_channel && navigator.locks,LYH_channel)

export async function LYH_slot(LYH_fetch, LYH_valid, LYH_delay) {
  if (!LYH_valid()) return false
  const LYH_response = await LYH_fetch()
  LYH_trace('slot-'+LYH_response.status)
  if (LYH_response.status === 429 || LYH_response.status === 503) {
    await LYH_delay(1400 + Math.random()*650)
    return false
  }
  if (!LYH_response.ok) return false
  if (LYH_response.headers.get('X-LYH-Slot') === '1') return LYH_response.ok && LYH_valid()
  // 未部署 Nginx 的本地开发版仅用同源锁与共享时间戳。
  if (!navigator.locks) return LYH_valid()
  return navigator.locks.request('LYH_slot_v9',async () => {
    try {
      const LYH_gap = Number(localStorage.getItem('LYH_drive_start')) + 420 - Date.now()
      if (LYH_gap>0) await LYH_delay(Math.min(420,LYH_gap))
      localStorage.setItem('LYH_drive_start',String(Date.now()))
    } catch { /* 本页队列仍有效 */ }
    return LYH_valid()
  })
}
export function LYH_getSlot(LYH_valid) {
  if (!LYH_browser) return true
  return LYH_slot(()=>fetch('/LYH-driving-slot',{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(18000)}),
    LYH_valid,LYH_ms=>new Promise(LYH_done=>setTimeout(LYH_done,LYH_ms)))
}

export function LYH_trace(LYH_kind) {
  if (typeof window !== 'undefined' && window.__LYH_trace11)
    window.dispatchEvent(new CustomEvent('LYH-road', {detail: LYH_kind}))
}

function LYH_hasPath(LYH_value) {
  return Array.isArray(LYH_value?.path) && LYH_value.path.length >= 2 &&
    LYH_value.path.every(LYH_point => Array.isArray(LYH_point) && LYH_point.length === 2 &&
      Number.isFinite(LYH_point[0]) && Number.isFinite(LYH_point[1]))
}
export function LYH_completeRoad(LYH_value) {
  return LYH_hasPath(LYH_value) && LYH_value.seconds > 0 && Number.isFinite(LYH_value.seconds)
}

// 放行异常、SDK 空结果和超时都重新进入同一队列。失效的绘制绝不重试。
export async function LYH_reliable(LYH_run, LYH_valid, LYH_sleep, LYH_retry) {
  for (let LYH_i=0; LYH_i<3 && LYH_valid(); LYH_i++) {
    if (LYH_i) {
      LYH_retry?.()
      await LYH_sleep(LYH_i === 1 ? 850 : 2400)
      if (!LYH_valid()) break
    }
    try {
      const LYH_road = await LYH_run()
      if (!LYH_valid()) return null
      if (LYH_hasPath(LYH_road)) return LYH_road
      LYH_trace('empty')
    } catch (LYH_error) {
      LYH_trace(LYH_error?.name === 'TimeoutError' ? 'timeout' : 'exception')
    }
  }
  return null
}

const LYH_page = typeof window !== 'undefined' && globalThis.crypto?.randomUUID?.()
let LYH_unavailable = 0
async function LYH_post(LYH_data, LYH_limit) {
  const LYH_response = await fetch('/api/v1/trip/road-window', {
    method:'POST', credentials:'same-origin', cache:'no-store', signal:AbortSignal.timeout(LYH_limit),
    headers:{'Content-Type':'application/json'}, body:JSON.stringify(LYH_data)
  })
  if (!LYH_response.ok) throw new Error('road-window unavailable')
  return LYH_response.json()
}

// 只对有持久化编号的路书启用，未登录、旧版服务或服务不可用时仍可走原队列。
export async function LYH_relay(LYH_draft, LYH_key, LYH_query, LYH_valid) {
  if (!LYH_valid()) return null
  if (!LYH_page || !Number.isSafeInteger(LYH_draft) || LYH_draft < 1 || Date.now()<LYH_unavailable)
    return LYH_query()
  let LYH_ask
  try {
    const LYH_digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(LYH_key))
    const LYH_id = Array.from(new Uint8Array(LYH_digest), LYH_byte => LYH_byte.toString(16).padStart(2,'0')).join('')
    LYH_ask = {draft: LYH_draft, key: LYH_id, page: LYH_page}
    if (!LYH_valid()) return null
    const LYH_answer = await LYH_post(LYH_ask, 5600)
    if (LYH_answer.mode === 'shared' && LYH_completeRoad(LYH_answer.road)) {
      LYH_trace('peer')
      return LYH_valid() ? LYH_answer.road : null
    }
    if (LYH_answer.mode === 'lead') LYH_ask.lease = LYH_answer.lease
    if (LYH_answer.mode === 'direct') LYH_trace('direct')
  } catch {
    LYH_unavailable = Date.now() + 30000
    LYH_trace('relay-fallback')
  }
  let LYH_road
  try {
    if (LYH_valid()) LYH_road = await LYH_query()
    return LYH_road
  } finally {
    if (LYH_ask?.lease) {
      const LYH_output = LYH_completeRoad(LYH_road) && LYH_road.path.length <= 10000 && LYH_road.meters > 0 ? LYH_road : null
      LYH_post({...LYH_ask, road: LYH_output}, 2200).catch(() => LYH_trace('relay-release-error'))
    }
  }
}