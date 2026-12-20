import { ref } from 'vue'
import { useChatStore } from '@/stores/chat'
import { LYH_makePreferenceSnapshot } from '@/utils/LYH_routePreferences'

/**
 * 通用 SSE fetch 封装 — 读取流式响应并按事件类型分派回调。
 *
 * @param {string} url   请求 URL
 * @param {object} body  请求体（JSON）
 * @param {object} callbacks  事件回调映射 { onToken, onDone, onTripCard, ... }
 * @param {object} opts  可选配置 { signal, retry }
 * @returns {Promise<void>}
 */
export async function streamFetch(url, body, callbacks = {}, opts = {}) {
  const {
    onToken = () => {},
    onDone = () => {},
    onError = () => {},
    onTripCard = () => {},
    onFoodCard = () => {},
    onHeritageCard = () => {},
    onAsk = () => {},
    onThinking = () => {},
    onSources = () => {},
    onRouteWeather = () => {},
    onRouteFoods = () => {},
    onRouteHeritages = () => {},
    onRouteHotels = () => {},
    onPlanFailed = () => {},
  } = callbacks

  const { signal } = opts

  // JWT 通过 HttpOnly Cookie 自动携带
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(body),
    signal,
  })

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let LYH_receivedDone = false

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      try {
        const data = JSON.parse(line.slice(6))
        switch (data.type) {
          case 'token':
            onToken(data.content)
            break
          case 'thinking':
            onThinking(data.label)
            break
          case 'ask':
            onAsk(data.question, data.options, data.intent, data.intents)
            break
          case 'trip_card':
            onTripCard(data.plan)
            break
          case 'food_card':
            onFoodCard(data.items, data.summary)
            break
          case 'heritage_card':
            onHeritageCard(data.item)
            break
          case 'done':
            LYH_receivedDone = true
            // 传完整负载（含 session_id / intents），由调用方按需取用
            onDone(data)
            break
          case 'error':
            onError(data.message || '未知错误')
            break
          case 'sources':
            onSources(data.sources || [])
            break
          case 'plan_failed':
            onPlanFailed(data)
            break
          // ── Phase 2: Route Enrichment Events ──
          case 'route_weather':
            onRouteWeather(data)
            break
          case 'route_foods':
            onRouteFoods(data)
            break
          case 'route_heritages':
            onRouteHeritages(data)
            break
          case 'route_hotels':
            onRouteHotels(data)
            break
        }
      } catch {
        // 忽略 JSON 解析错误
      }
    }
  }
  if (url.includes('/trip/plan/') && !LYH_receivedDone) throw new Error('本次规划响应中断')
}

export function useSSE() {
  const isStreaming = ref(false)
  const error = ref(null)
  let abortController = null

  async function streamChat(sessionId, message, callbacks = {}) {
    const chatStore = useChatStore()
    // 局部 controller 令牌：abort() 后立刻发起的新流会替换 abortController，
    // 旧流的 finally 不得清掉新流的状态
    const myController = new AbortController()
    abortController = myController
    isStreaming.value = true
    error.value = null

    const base = import.meta.env.VITE_API_BASE || '/api/v1'

    try {
      await streamFetch(`${base}/ai/chat`, { session_id: sessionId || null, message, ...LYH_makePreferenceSnapshot() }, {
        ...callbacks,
        onDone(data) {
          chatStore.clearThinking()
          if (data?.intents?.length) {
            chatStore.setLastAssistantIntents(data.intents)
          } else if (data?.intent) {
            chatStore.setIntent(data.intent)
          }
          callbacks.onDone?.(data)
        },
      }, { signal: myController.signal })
    } catch (e) {
      if (e.name !== 'AbortError') {
        error.value = e.message || '连接失败'
        callbacks.onError?.(error.value)
      }
    } finally {
      if (abortController === myController) {
        isStreaming.value = false
        abortController = null
      }
    }
  }

  /**
   * SSE 流式行程规划 — 用于 TripCreate 页面。
   *
   * @param {object}   params    { origin, days, crowd_type, interests, budget }
   * @param {object}   callbacks SSE 事件回调
   *   新增可选回调（不改变既有回调语义）：
   *   - onReconnecting(attempt, maxRetries) 断流后进入第 attempt 次自动重连
   *   - onExhausted(message)               重连次数耗尽（整组结束）；未提供时回退到 onError
   * @returns {Promise<void>}
   */
  async function streamTripPlan(params, callbacks = {}) {
    // 同 streamChat：局部 controller 令牌防 abort 竞态
    let myController = new AbortController()
    abortController = myController
    isStreaming.value = true
    error.value = null

    const base = import.meta.env.VITE_API_BASE || '/api/v1'
    const maxRetries = 2
    const backoffs = [1000, 3000]

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      try {
        await streamFetch(`${base}/trip/plan/stream`, params, callbacks, {
          signal: myController.signal,
        })
        break // 成功则退出循环
      } catch (e) {
        if (e.name === 'AbortError') break
        if (attempt < maxRetries) {
          console.warn(`[useSSE] SSE retry ${attempt + 1}/${maxRetries} after ${backoffs[attempt]}ms`)
          // 通知回调重连中
          callbacks.onThinking?.(`连接中断，正在重连... (${attempt + 1}/${maxRetries})`)
          callbacks.onReconnecting?.(attempt + 1, maxRetries)
          await new Promise(r => setTimeout(r, backoffs[attempt]))
          // 重试前若已被 abort 接管（abortController 不再指向本流），停止重试
          if (abortController !== myController) break
          // 重置 controller 以便重试
          myController = new AbortController()
          abortController = myController
        } else {
          error.value = e.message || '连接失败'
          // 重连耗尽：优先走专用回调（调用方据此判定整组结束），未提供时保持旧行为
          if (callbacks.onExhausted) callbacks.onExhausted(error.value)
          else callbacks.onError?.(error.value)
        }
      }
    }
    if (abortController === myController) {
      isStreaming.value = false
      abortController = null
    }
  }

  function abort() {
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    isStreaming.value = false
  }

  return { isStreaming, error, streamChat, streamTripPlan, streamFetch, abort }
}
