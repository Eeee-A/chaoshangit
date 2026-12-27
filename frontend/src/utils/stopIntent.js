/**
 * 本地即时停止意图检测 — 供 CustomerService.vue / ChatWidget.vue 共用。
 *
 * AI 流式生成中，用户发送"停止/等等/先不要生成"这类消息时需要立刻打断，
 * 走本地正则（零延迟）而非 LLM 判定。设计约束：
 * - 仅在 isStreaming 时调用（空闲时"停止"当普通消息发给后端）
 * - 长句视为新问题，避免误伤"停止内耗怎么办"这类正常提问
 */

// 完整匹配（去尾部语气词/标点后）
const EXACT = /^(停|停止|停下|停一下|暂停|别说了|别生成了|别回答了|先别|先不要|先不用|先等等|不用了|不用说了|不要说了|取消|算了|等等|等一下|等一等|stop|cancel|wait)$/i

// 前缀匹配："停止生成""先不要回答""别写了"等
const PREFIX = /^(停止|先不要|先别|不要|别)(生成|回答|说|输出|写)/

/**
 * @param {string} text 用户输入
 * @returns {boolean} 是否为停止生成意图
 */
export function isStopIntent(text) {
  const t = (text || '').trim()
  if (!t || t.length > 12) return false
  // 去掉结尾的空白、常见标点与语气词再匹配
  const norm = t.replace(/[\s，,。.!！?？~～吧啦了呀哦]+$/g, '')
  return EXACT.test(norm) || PREFIX.test(norm)
}
