<template>
  <div class="chat-page">
    <BackButton />
    <div class="chat-container">
      <!-- 侧边栏：会话列表 -->
      <aside class="chat-sidebar">
        <div class="sidebar-header">
          <h2>💬 智能客服</h2>
          <el-button :icon="Plus" circle size="small" @click="newChat" />
        </div>

        <div class="session-list">
          <div
            v-for="s in sessions"
            :key="s.session_id"
            :class="['session-item', { active: s.session_id === activeSession }]"
            @click="switchSession(s.session_id)"
          >
            <div class="session-info">
              <span class="session-title">{{ s.title }}</span>
              <span class="session-time">{{ s.updated_at?.slice(0, 10) }}</span>
            </div>
            <span class="session-count">{{ s.message_count }}</span>
          </div>
          <EmptyState v-if="!sessions.length" description="空杯待茶，还没有对话记录" />
        </div>
      </aside>

      <!-- 移动端会话抽屉（≤767px 侧栏隐藏后的会话入口） -->
      <el-drawer
        v-model="sessionDrawerOpen"
        direction="ltr"
        size="280"
        :with-header="false"
        class="session-drawer"
      >
        <div class="sidebar-header">
          <h2>💬 历史会话</h2>
          <el-button :icon="Plus" circle size="small" @click="newChat(); sessionDrawerOpen = false" />
        </div>
        <div class="session-list">
          <div
            v-for="s in sessions"
            :key="s.session_id"
            :class="['session-item', { active: s.session_id === activeSession }]"
            @click="switchSession(s.session_id); sessionDrawerOpen = false"
          >
            <div class="session-info">
              <span class="session-title">{{ s.title }}</span>
              <span class="session-time">{{ s.updated_at?.slice(0, 10) }}</span>
            </div>
            <span class="session-count">{{ s.message_count }}</span>
          </div>
          <EmptyState v-if="!sessions.length" description="空杯待茶，还没有对话记录" />
        </div>
      </el-drawer>

      <!-- 聊天主区域 -->
      <main class="chat-main">
        <!-- 主区头部 — 与悬浮窗一致的"工夫茶"身份条 -->
        <header class="chat-main-header">
          <button class="mobile-sessions-btn" type="button" aria-label="历史会话" @click="sessionDrawerOpen = true">
            <el-icon><Menu /></el-icon>
          </button>
          <span class="chat-seal">潮</span>
          <div class="chat-main-title">
            <strong>潮小文 · AI茶伴</strong>
            <span>懂茶懂吃的潮汕本地朋友</span>
          </div>
          <button class="mobile-new-btn" type="button" aria-label="新对话" @click="newChat">
            <el-icon><Plus /></el-icon>
          </button>
        </header>
        <div class="porcelain-bar"></div>

        <!-- 欢迎状态 -->
        <div v-if="!activeSession && messages.length === 0" class="chat-welcome">
          <span class="chat-seal chat-seal--lg">潮</span>
          <h1>潮小文 · AI茶伴</h1>
          <p class="welcome-text">{{ welcomeText }}</p>
          <div class="suggestions">
            <button
              v-for="q in suggestions"
              :key="q"
              class="tea-pill"
              @click="sendMessage(q)"
            >{{ q }}</button>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-else class="message-list" ref="msgListRef">
          <div
            v-for="(msg, i) in messages"
            :key="msg.id || i"
            :class="['message', msg.role]"
          >
            <div :class="['msg-avatar', msg.role === 'user' ? 'msg-avatar--user' : 'msg-avatar--ai']">
              {{ msg.role === 'user' ? '我' : '潮' }}
            </div>
            <div class="msg-body">
              <!-- 文本消息（空内容的流式占位由下方"思考中"气泡呈现） -->
              <div class="msg-bubble" v-if="(msg.type === 'text' || !msg.type) && msg.content">
                <div class="msg-content">{{ msg.content }}</div>
                <span v-if="msg.isStreaming" class="typing-cursor">|</span>
              </div>

              <!-- 已停止生成标记 -->
              <div v-if="msg.stopped" class="msg-stopped">已停止生成</div>

              <!-- 连接失败重试 -->
              <button
                v-if="msg._retryContent && !isStreaming"
                class="tea-pill retry-pill"
                @click="retryMessage(msg)"
              >🔄 重试</button>

              <!-- 参考来源 -->
              <div v-if="msg.sources?.length" class="msg-sources">
                <span class="source-label">📚 参考：</span>
                <el-tag
                  v-for="(s, si) in msg.sources"
                  :key="si"
                  size="small"
                  round
                >{{ s.title || s.name }}</el-tag>
              </div>

              <!-- 行程方案卡片（结构化数据） -->
              <div v-if="msg.tripPlans?.length" class="trip-cards">
                <div
                  v-for="(plan, pi) in msg.tripPlans"
                  :key="pi"
                  :class="['trip-card', { 'trip-card-error': plan.error }]"
                >
                  <div class="trip-card-header">
                    <span :class="['plan-badge', 'plan-' + (plan.plan_id || 'A')]">
                      {{ plan.plan_id === 'A' ? '🍲' : plan.plan_id === 'B' ? '🏛️' : '🗺️' }}
                      方案{{ plan.plan_id }}
                    </span>
                    <strong>{{ plan.title || plan.theme }}</strong>
                  </div>
                  <div class="trip-card-summary">
                    {{ plan.error ? '⚠️ ' + plan.summary : plan.summary }}
                  </div>
                  <div v-if="!plan.error && plan.days" class="trip-card-days">
                    <div class="trip-day-chip" v-for="d in plan.days.slice(0, 3)" :key="d.day">
                      Day{{ d.day }} {{ d.title }}
                    </div>
                  </div>
                  <div v-if="!plan.error && plan.estimated_cost" class="trip-card-cost">
                    💰 预估人均：¥{{ plan.estimated_cost.total || '—' }}
                  </div>
                  <!-- Phase 2: Enrichment 摘要 -->
                  <div v-if="plan.enrichment" class="trip-card-enrich">
                    <span v-if="plan.enrichment.weather?.length" class="enrich-badge weather">🌤️ {{ plan.enrichment.weather.length }}处天气</span>
                    <span v-if="plan.enrichment.foods?.length" class="enrich-badge food">🍲 {{ plan.enrichment.foods.length }}家美食</span>
                    <span v-if="plan.enrichment.heritages?.length" class="enrich-badge heritage">🏛️ {{ plan.enrichment.heritages.length }}项非遗</span>
                    <span v-if="plan.enrichment.hotels?.length" class="enrich-badge hotel">🏨 {{ plan.enrichment.hotels.length }}家酒店</span>
                  </div>
                </div>
              </div>

              <!-- 行程文字（来自 ChatWidget 的 trip_text 格式） -->
              <div v-if="msg.type === 'trip_text'" class="trip-text-content" v-html="msg.content"></div>

              <!-- 美食推荐卡片 -->
              <div v-if="msg.foodItems?.length" class="food-cards">
                <div v-if="msg.foodSummary" class="food-summary">{{ msg.foodSummary }}</div>
                <div class="food-card" v-for="(item, fi) in msg.foodItems" :key="fi">
                  <img
                    v-if="item.image_url"
                    :src="item.image_url"
                    :alt="item.name"
                    class="food-card-img"
                    @error="e => e.target.style.display = 'none'"
                  />
                  <div class="food-card-info">
                    <div class="food-card-name">
                      {{ item.name }}
                      <el-tag size="small" round v-if="item.score">{{ (item.score * 10).toFixed(0) }}分</el-tag>
                    </div>
                    <div class="food-card-reason">{{ item.reason }}</div>
                  </div>
                </div>
              </div>

              <!-- cardData 格式的美食卡片（来自 ChatWidget） -->
              <div v-if="msg.type === 'food_card' && msg.cardData?.items" class="food-cards">
                <div v-if="msg.cardData.summary" class="food-summary">{{ msg.cardData.summary }}</div>
                <div class="food-card" v-for="(item, fi) in msg.cardData.items" :key="fi">
                  <img
                    v-if="item.image_url"
                    :src="item.image_url"
                    :alt="item.name"
                    class="food-card-img"
                    @error="e => e.target.style.display = 'none'"
                  />
                  <div class="food-card-info">
                    <div class="food-card-name">
                      {{ item.name }}
                      <el-tag size="small" round v-if="item.score">{{ (item.score * 10).toFixed(0) }}分</el-tag>
                    </div>
                    <div class="food-card-reason">{{ item.reason }}</div>
                  </div>
                </div>
              </div>

              <!-- 快捷选项（追问） -->
              <div v-if="msg._quickOptions?.length && !msg.isStreaming" class="quick-options">
                <el-button
                  v-for="opt in msg._quickOptions"
                  :key="opt"
                  size="small"
                  round
                  @click="sendMessage(opt)"
                >{{ opt }}</el-button>
              </div>

              <!-- 意图导航按钮（多意图，主次分明） -->
              <div
                v-if="msg.intents?.length && !msg.isStreaming"
                class="intent-nav"
              >
                <el-button
                  v-for="(item, idx) in msg.intents.filter(i => INTENT_CONFIG[i.intent]).slice(0, 3)"
                  :key="item.intent"
                  :type="item.primary ? 'primary' : 'default'"
                  :class="{ 'is-primary-intent': item.primary, 'is-secondary-intent': !item.primary }"
                  round
                  @click="router.push(INTENT_CONFIG[item.intent].path)"
                >
                  {{ item.primary ? INTENT_CONFIG[item.intent].label : (INTENT_CONFIG[item.intent].secondaryLabel || INTENT_CONFIG[item.intent].label) }}
                </el-button>
              </div>
            </div>
          </div>

          <!-- 思考中（占位消息尚无内容时显示）— 工夫茶蒸汽三点 -->
          <div v-if="showThinking" class="message assistant">
            <div class="msg-avatar msg-avatar--ai">潮</div>
            <div class="msg-body">
              <div class="msg-bubble thinking">
                <span class="steam-dot" />
                <span class="steam-dot" />
                <span class="steam-dot" />
                <span class="thinking-label">{{ thinkingLabel || '冲泡中...' }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 输入框：生成中不禁用（可输入"停止"打断，或直接追问打断并重问） -->
        <div class="chat-input-bar">
          <el-input
            v-model="inputText"
            placeholder="输入您的问题..."
            maxlength="2000"
            show-word-limit
            @keyup.enter="sendMessage()"
          >
            <template #append>
              <el-button
                v-if="isStreaming"
                :icon="VideoPause"
                class="stop-btn"
                @click="stopGeneration"
              >停止</el-button>
              <el-button
                v-else
                :icon="Promotion"
                :disabled="!inputText.trim()"
                @click="sendMessage()"
              >发送</el-button>
            </template>
          </el-input>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Plus, Promotion, VideoPause, Menu } from '@element-plus/icons-vue'
import { useChatStore, INTENT_CONFIG } from '@/stores/chat'
import { useUserStore } from '@/stores/user'
import { useSSE } from '@/composables/useSSE'
import { isStopIntent } from '@/utils/stopIntent'
import { chatApi } from '@/api/chat'
const getChatSession = chatApi.session.bind(chatApi)
const getChatHistory = chatApi.history.bind(chatApi)
import BackButton from '@/components/common/BackButton.vue'
import EmptyState from '@/components/common/EmptyState.vue'

const chatStore = useChatStore()
const userStore = useUserStore()
const router = useRouter()
const { isStreaming, streamChat, abort } = useSSE()

const activeSession = ref('')
const sessions = ref([])
const inputText = ref('')
const thinkingLabel = ref('思考中...')
const streamingMessageId = ref(null)
const msgListRef = ref(null)
const sessionDrawerOpen = ref(false)   // 移动端会话抽屉

const messages = computed(() => chatStore.messages)

// 思考指示：正在流式且 assistant 消息尚未创建或尚无内容时显示
const showThinking = computed(() => {
  if (!isStreaming.value) return false
  // 消息尚未创建 → 思考指示器接管
  if (!streamingMessageId.value) return true
  // 消息已创建但无内容 → 继续显示思考指示器
  const m = chatStore.messages.find(x => x.id === streamingMessageId.value)
  return !m || (!m.content && !m.tripPlans?.length && !m.foodItems?.length)
})

const welcomeText = '您好！我是潮小文，你的潮汕文化AI茶伴 🍵 可以问我关于潮汕美食、非遗、旅游、民俗等任何问题～'
const suggestions = [
  '潮汕有什么必吃的美食？',
  '工夫茶有什么讲究？',
  '英歌舞是什么？',
  '推荐一条3天旅游路线',
  '潮汕有哪些非遗项目？',
]

// 同步 chatStore 的 sessionId 到本地 activeSession
watch(() => chatStore.sessionId, (sid) => {
  if (sid) activeSession.value = sid
})

// 监听用户身份变化：登出/切换账号时重置聊天状态，防止跨用户数据混淆
let _lastUserId = userStore.user?.id
watch(() => userStore.user?.id, (newId) => {
  if (newId === _lastUserId) return
  _lastUserId = newId
  if (isStreaming.value) abort()
  chatStore.resetSession()
  activeSession.value = ''
  streamingMessageId.value = null
  refreshSessions()
})

// 页面加载时，如果 widget 已有聊天内容，自动同步
onMounted(async () => {
  await refreshSessions()

  if (userStore.isLoggedIn) {
    // 登录用户：store 中有消息则显示；否则自动加载最近会话
    if (chatStore.messages.length > 0) {
      activeSession.value = chatStore.sessionId
    } else if (sessions.value.length > 0) {
      switchSession(sessions.value[0].session_id)
    }
  } else {
    // 游客：store 中有消息则显示；否则恢复上次会话
    if (chatStore.messages.length > 0) {
      activeSession.value = chatStore.sessionId
    } else {
      const lastSid = localStorage.getItem('guest_last_session_id')
      if (lastSid && sessions.value.some(s => s.session_id === lastSid)) {
        switchSession(lastSid)
      }
    }
  }
})

// 组件卸载时中止 SSE 连接，防止内存泄漏和后台持续请求
onBeforeUnmount(() => {
  abort()
})

async function refreshSessions() {
  if (userStore.isLoggedIn) {
    try {
      const data = await getChatHistory({ page_size: 10 })
      sessions.value = data.items || []
    } catch (e) {
      console.error('[CustomerService] refreshSessions 失败:', e)
    }
  } else {
    // 游客：从 localStorage 加载会话列表
    sessions.value = chatStore.loadGuestSessions()
  }
}

function newChat() {
  if (isStreaming.value) finalizeAborted()
  chatStore.startNewSession()  // 存档当前会话到 localStorage/DB，再清空
  refreshSessions()            // 刷新侧边栏（此时旧会话已存档）
  activeSession.value = ''
  streamingMessageId.value = null
}

async function switchSession(sid) {
  if (isStreaming.value) finalizeAborted()
  activeSession.value = sid
  chatStore.setSessionId(sid)

  if (userStore.isLoggedIn) {
    try {
      const data = await getChatSession(sid)
      // 将会话历史加载到 chatStore
      chatStore.messages = (data.items || []).map(item => {
        const base = {
          id: item.id || Date.now() + '_' + Math.random().toString(36).slice(2, 8),
          role: item.role || 'assistant',
          type: 'text',
          content: item.content || '',
          cardData: null,
          time: item.created_at || new Date().toISOString(),
          sources: item.sources || [],
          tripPlans: item.tripPlans || [],
          foodItems: [],
          foodSummary: '',
          isStreaming: false,
        }

        // 兜底：检测美食推荐 JSON 遗留数据（agent_dispatcher 旧版曾将 json.dumps 落库）
        if (item.role === 'assistant' && item.content) {
          try {
            const parsed = JSON.parse(item.content)
            if (parsed.recommendations && Array.isArray(parsed.recommendations)) {
              base.content = parsed.summary || ''
              base.foodItems = parsed.recommendations.map(r => ({
                ...r,
                id: r.food_id || r.id,
                image_url: r.image_url || '',
              }))
              base.foodSummary = parsed.summary || ''
            }
          } catch {
            // 非 JSON，保持原样
          }
        }

        return base
      })
    } catch {
      chatStore.messages = []
    }
  } else {
    // 游客：从 localStorage 加载消息
    chatStore.messages = chatStore.loadGuestMessages(sid)
  }

  streamingMessageId.value = null
  await scrollToBottom()
}

// ============ SSE AI 调用（经 useSSE 组合式复用流式解析与 abort） ============
async function sendToAI(userContent) {
  const sessionId = activeSession.value || chatStore.sessionId || ''

  // 生成本轮消息 ID — 延迟创建 assistant 消息，等首个内容到达时才 push 到 messages
  // 等待期间由 showThinking（思考指示器）接管，避免出现两个"潮"头像
  const msgId = Date.now() + '_' + Math.random().toString(36).slice(2, 8)
  let assistantMsg = null
  streamingMessageId.value = null
  thinkingLabel.value = '冲泡中...'

  // 幂等创建 assistant 消息（首个内容到达时调用）
  function ensureAssistantMsg() {
    if (assistantMsg) return
    assistantMsg = {
      id: msgId,
      role: 'assistant',
      type: 'text',
      content: '',
      cardData: null,
      time: new Date().toISOString(),
      sources: [],
      tripPlans: [],
      foodItems: [],
      foodSummary: '',
      isStreaming: true,
      enrichment: null,
    }
    chatStore.messages.push(assistantMsg)
    streamingMessageId.value = msgId
  }

  // Phase 2: 路线富化事件 → 注入对应方案卡片
  // 增量先于卡片到达时先缓存（LYH_pendingEnrichment），卡片到达后回填
  const LYH_pendingEnrichment = {}
  const applyEnrichment = (data) => {
    const planId = data.plan_id
    const enrichType = data.type
    if (!planId) return
    const dataKey = enrichType.replace('route_', '')
    const LYH_payload = data[dataKey] || data[dataKey + 's'] || data
    const plan = assistantMsg?.tripPlans.find(p => p.plan_id === planId)
    if (!plan) {
      LYH_pendingEnrichment[planId] = { ...(LYH_pendingEnrichment[planId] || {}), [dataKey]: LYH_payload }
      chatStore.updateMessageEnrichment(msgId, planId, enrichType, data)
      return
    }
    if (!plan.enrichment) plan.enrichment = {}
    plan.enrichment[dataKey] = LYH_payload
    chatStore.updateMessageEnrichment(msgId, planId, enrichType, data)
  }

  await streamChat(sessionId, userContent, {
    onThinking(label) {
      thinkingLabel.value = label || '思考中...'
    },
    async onToken(token) {
      ensureAssistantMsg()
      assistantMsg.content += token
      chatStore.updateMessage(msgId, { content: assistantMsg.content })
      await scrollToBottom()
    },
    onSources(sources) {
      ensureAssistantMsg()
      chatStore.updateMessage(msgId, { sources: sources || [] })
    },
    async onTripCard(plan) {
      if (!plan?.LYH_complete) return
      ensureAssistantMsg()
      // 回填「增量先于卡片」时缓存的周边信息（卡片自带 enrichment 优先）
      const LYH_cached = LYH_pendingEnrichment[plan.plan_id]
      const LYH_merged = LYH_cached
        ? { ...plan, enrichment: { ...LYH_cached, ...(plan.enrichment || {}) } }
        : plan
      delete LYH_pendingEnrichment[plan.plan_id]
      const LYH_index = assistantMsg.tripPlans.findIndex(LYH_plan => LYH_plan.plan_id === plan.plan_id)
      if (LYH_index >= 0) assistantMsg.tripPlans.splice(LYH_index, 1, LYH_merged)
      else assistantMsg.tripPlans.push(LYH_merged)
      chatStore.updateMessage(msgId, { tripPlans: [...assistantMsg.tripPlans] })
      await scrollToBottom()
    },
    async onFoodCard(items, summary) {
      ensureAssistantMsg()
      assistantMsg.foodItems = items || []
      assistantMsg.foodSummary = summary || ''
      chatStore.updateMessage(msgId, {
        foodItems: assistantMsg.foodItems,
        foodSummary: assistantMsg.foodSummary,
      })
      await scrollToBottom()
    },
    onHeritageCard(item) {
      if (!item) return
      ensureAssistantMsg()
      const name = item.name || ''
      const desc = item.description || ''
      assistantMsg.content = assistantMsg.content
        ? assistantMsg.content + `\n\n🎭 【${name}】\n${desc}`
        : `🎭 【${name}】\n${desc}`
      chatStore.updateMessage(msgId, { content: assistantMsg.content })
    },
    onAsk(question, options, intent, intents) {
      ensureAssistantMsg()
      assistantMsg.content = question || assistantMsg.content
      assistantMsg._quickOptions = options || []
      if (intents?.length) {
        assistantMsg.intents = intents
        chatStore.setIntent(intent || (intents.find(i => i.primary) || intents[0]).intent)
      } else if (intent) {
        assistantMsg.intent = intent
        assistantMsg.intents = [{ intent, confidence: 1.0, primary: true }]
        chatStore.setIntent(intent)
      }
      chatStore.updateMessage(msgId, {
        content: assistantMsg.content,
        _quickOptions: assistantMsg._quickOptions,
        intents: assistantMsg.intents || [],
        intent: assistantMsg.intent || null,
      })
    },
    onRouteWeather: applyEnrichment,
    onRouteFoods: applyEnrichment,
    onRouteHeritages: applyEnrichment,
    onRouteHotels: applyEnrichment,
    async onDone(data) {
      if (data?.session_id) {
        activeSession.value = data.session_id
        chatStore.setSessionId(data.session_id)
      }
      // 游客：先存档到 localStorage，再刷新侧边栏（否则 refreshSessions 读到空数据）
      if (!userStore.isLoggedIn) {
        chatStore.saveCurrentGuestSession()
      }
      if (data?.session_id) {
        await refreshSessions()
      }
      // intents 引导文字由 streamChat 包装器的 setLastAssistantIntents 统一附加（幂等）
    },
    async onError(message) {
      ensureAssistantMsg()
      assistantMsg.content = (assistantMsg.content || '')
        + (assistantMsg.content ? '\n\n' : '')
        + `❌ ${message || '连接出了点问题，请稍后重试'}`
      chatStore.updateMessage(msgId, {
        content: assistantMsg.content,
        _retryContent: userContent,
      })
      // 游客：出错时也保存已有消息
      if (!userStore.isLoggedIn) {
        chatStore.saveCurrentGuestSession()
      }
      // 出错也刷新侧边栏（部分消息已存档，应显示在列表中）
      await refreshSessions()
    },
  })

  // 流结束（正常完成 / 出错；被打断时由 finalizeAborted 先行处理）
  if (assistantMsg) {
    chatStore.updateMessage(msgId, { isStreaming: false })
    if (streamingMessageId.value === msgId) streamingMessageId.value = null

    // AI 完全没回复（且非被打断/已报错）→ 诚实提示 + 重试
    const finalMsg = chatStore.messages.find(m => m.id === msgId)
    if (
      finalMsg && !finalMsg.stopped && !finalMsg._retryContent
      && !finalMsg.content && !finalMsg.tripPlans?.length
      && !finalMsg.foodItems?.length && !finalMsg._quickOptions?.length
    ) {
      chatStore.updateMessage(msgId, {
        content: '哎呀，这次没能生成回复，请稍后再试呐',
        _retryContent: userContent,
      })
    }
  } else {
    // 流结束但 assistant 消息从未创建（没有任何内容到达）
    streamingMessageId.value = null
  }
  await scrollToBottom()
}

// ============ 停止 / 打断 ============

/** 中止当前流：abort SSE + 给被打断的消息打"已停止生成"标记 */
function finalizeAborted() {
  abort()
  thinkingLabel.value = '思考中...'
  if (streamingMessageId.value) {
    chatStore.updateMessage(streamingMessageId.value, { isStreaming: false, stopped: true })
    streamingMessageId.value = null
  }
  // 游客：停止生成时保存已有消息
  if (!userStore.isLoggedIn) {
    chatStore.saveCurrentGuestSession()
  }
  // 刷新侧边栏（被打断的对话也需要出现在会话列表中）
  refreshSessions()
  // 服务端说明：abort 断开 SSE 后该轮 user+partial 不落库（cs_agent 流完成后才持久化），
  // 本地保留 partial，重拉会话历史时该轮消失 — 预期行为
}

/** 输入条 ⏹ 停止按钮 */
function stopGeneration() {
  if (isStreaming.value) finalizeAborted()
}

/** 连接失败后的重试（不重复上屏用户气泡） */
async function retryMessage(msg) {
  const content = msg._retryContent
  if (!content || isStreaming.value) return
  chatStore.updateMessage(msg.id, { _retryContent: null })
  await sendToAI(content)
}

// ============ 发送消息入口 ============
async function sendMessage(text) {
  const content = (text || inputText.value).trim()
  if (!content) return

  // 生成中的新输入：先打断当前生成
  if (isStreaming.value) {
    finalizeAborted()
    if (isStopIntent(content)) {
      // 停止指令：上屏用户气泡，不发后端，就绪下一轮
      chatStore.addMessage('user', content)
      inputText.value = ''
      await scrollToBottom()
      return
    }
    // 非停止 → 作为新提问继续发送
  }

  chatStore.addMessage('user', content)
  inputText.value = ''
  await scrollToBottom()

  await sendToAI(content)

  if (!activeSession.value && chatStore.sessionId) {
    activeSession.value = chatStore.sessionId
  }
}

async function scrollToBottom() {
  await nextTick()
  const el = msgListRef.value
  if (el) el.scrollTop = el.scrollHeight
}
</script>

<style scoped>
.chat-page { height: calc(100vh - 64px - 80px); padding: 0; }
.chat-container { display: flex; height: 100%; max-width: 1100px; margin: 0 auto; }

/* Sidebar */
.chat-sidebar {
  width: 260px;
  background: var(--surface);
  border-right: 1px solid oklch(0 0 0 / 0.06);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-lg);
  border-bottom: 1px solid oklch(0 0 0 / 0.06);
}

.sidebar-header h2 { font-size: var(--fs-base); color: var(--ink); margin: 0; }

.session-list { flex: 1; overflow-y: auto; padding: var(--space-sm); }

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-md);
  border-radius: 8px;
  border-left: 2px solid transparent;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s;
}

.session-item:hover { background: var(--brand-amber-wash); }
.session-item.active {
  background: var(--brand-amber-wash);
  border-left-color: var(--brand-red);
}

.session-info { flex: 1; min-width: 0; }
.session-title { display: block; font-size: var(--fs-sm); color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.session-time { font-size: var(--fs-xs); color: var(--muted); }
.session-count { background: var(--brand-red); color: #fff; font-size: var(--fs-xs); padding: 2px 8px; border-radius: 10px; }

/* Main chat */
.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

/* 主区头部 — 与悬浮窗一致的红渐变身份条 */
.chat-main-header {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-lg);
  background: linear-gradient(135deg, var(--brand-red) 0%, oklch(0.42 0.20 25) 100%);
  color: var(--text-inverse);
  flex-shrink: 0;
}

/* 嵌瓷三色收边条 */
.porcelain-bar {
  height: 4px;
  background: var(--gradient-porcelain);
  flex-shrink: 0;
}

/* 潮 印章（Login .logo-icon 同规格） */
.chat-seal {
  width: 36px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: oklch(1 0 0 / 0.16);
  border: 1px solid oklch(1 0 0 / 0.35);
  color: #fff;
  font-family: var(--font-display);
  font-size: var(--fs-lg);
  font-weight: 700;
  border-radius: 10px;
  flex-shrink: 0;
}

.chat-seal--lg {
  width: 64px;
  height: 64px;
  font-size: var(--fs-3xl);
  border-radius: 16px;
  background: var(--brand-red);
  border: none;
  margin-bottom: var(--space-md);
}

.chat-main-title {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
}
.chat-main-title strong {
  font-family: var(--font-display);
  font-size: var(--fs-base);
  line-height: 1.3;
}
.chat-main-title span {
  font-size: var(--fs-xs);
  opacity: 0.85;
}

/* 移动端专属按钮（桌面隐藏） */
.mobile-sessions-btn,
.mobile-new-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border: none;
  background: oklch(1 0 0 / 0.14);
  color: #fff;
  border-radius: 50%;
  cursor: pointer;
  font-size: 16px;
  flex-shrink: 0;
}

.chat-welcome {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-3xl);
  text-align: center;
}

.chat-welcome h1 {
  font-family: var(--font-display);
  font-size: var(--fs-2xl);
  color: var(--ink);
  margin: 0 0 var(--space-sm);
}
.welcome-text { color: var(--muted); max-width: 420px; line-height: 1.6; margin: 0 0 var(--space-xl); }

.suggestions { display: flex; flex-wrap: wrap; gap: var(--space-sm); justify-content: center; max-width: 480px; }

/* Messages */
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

.message { display: flex; gap: var(--space-sm); max-width: 85%; }
.message.user { align-self: flex-end; flex-direction: row-reverse; }
.message.assistant { align-self: flex-start; }

.msg-avatar {
  width: 36px; height: 36px;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0;
  font-weight: 700;
}

/* AI — 潮 印章方块 */
.msg-avatar--ai {
  background: var(--brand-red);
  color: #fff;
  font-family: var(--font-display);
  font-size: var(--fs-base);
  border-radius: 10px;
}

/* 用户 — 墨色圆 */
.msg-avatar--user {
  background: var(--ink);
  color: #fff;
  font-size: var(--fs-sm);
  border-radius: 50%;
}

.msg-body {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  min-width: 0;
}

.msg-bubble {
  padding: var(--space-md) var(--space-lg);
  border-radius: 16px;
  line-height: 1.7;
  font-size: var(--fs-sm);
}

/* 气泡 — 与悬浮窗 canonical spec 一致：红底用户 / 琥珀茶汤 AI */
.message.user .msg-bubble {
  background: var(--brand-red);
  color: var(--text-inverse);
  border-bottom-right-radius: 4px;
}
.message.assistant .msg-bubble {
  background: var(--brand-amber-wash);
  color: var(--text-primary);
  border: 1px solid oklch(0.58 0.18 80 / 0.12);
  border-bottom-left-radius: 4px;
}

.msg-content { white-space: pre-wrap; word-break: break-word; }

/* 已停止生成标记 */
.msg-stopped {
  font-size: var(--fs-xs);
  color: var(--muted);
  padding: 2px var(--space-xs) 0;
}

/* 连接失败重试按钮（复用全局 .tea-pill 外观基础上微调） */
.retry-pill {
  align-self: flex-start;
  cursor: pointer;
}

/* 打字机光标 */
.typing-cursor {
  display: inline-block;
  animation: blink 1s step-end infinite;
  color: var(--brand-amber);
  font-weight: 700;
}
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }

.msg-sources { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.source-label { font-size: var(--fs-xs); color: var(--muted); }

/* 思考动画 — 工夫茶蒸汽三点（与悬浮窗一致） */
.thinking { display: flex; align-items: flex-end; gap: 5px; padding: var(--space-md) var(--space-xl); }
.thinking-label { color: var(--muted); font-size: var(--fs-sm); margin-left: var(--space-xs); }
.steam-dot {
  border-radius: 50%;
  background: var(--brand-amber);
  animation: steam-bubble 1.2s ease-in-out infinite;
}
.steam-dot:nth-child(1) { width: 4px; height: 4px; }
.steam-dot:nth-child(2) { width: 5px; height: 5px; animation-delay: 0.2s; }
.steam-dot:nth-child(3) { width: 6px; height: 6px; animation-delay: 0.4s; }
@keyframes steam-bubble {
  0%, 100% { transform: translateY(0); opacity: 0.5; }
  50% { transform: translateY(-5px); opacity: 1; }
}

/* 快捷选项 */
.quick-options {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  padding-top: var(--space-xs);
}

/* Trip text (from ChatWidget) */
.trip-text-content {
  font-size: var(--fs-sm);
  line-height: 1.7;
  color: var(--ink);
}

/* ====== 行程卡片 ====== */
.trip-cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  max-width: 520px;
}

.trip-card {
  background: var(--surface);
  border: 1px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  padding: var(--space-md) var(--space-lg);
  box-shadow: 0 1px 6px oklch(0 0 0 / 0.03);
  transition: border-color 0.2s;
}

.trip-card:hover { border-color: var(--primary); }

.trip-card-error {
  border-color: oklch(0.55 0.18 28 / 0.3);
  background: oklch(0.55 0.18 28 / 0.04);
}

.trip-card-header {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-xs);
}

.plan-badge {
  padding: 2px 10px;
  border-radius: 10px;
  font-size: var(--fs-xs);
  font-weight: 600;
  color: #fff;
  white-space: nowrap;
}

.plan-A { background: var(--brand-red); }
.plan-B { background: var(--brand-amber); }
.plan-C { background: var(--brand-jade); }

.trip-card-header strong { font-size: var(--fs-sm); color: var(--ink); }

.trip-card-summary {
  font-size: var(--fs-sm);
  color: var(--muted);
  margin-bottom: var(--space-sm);
  line-height: 1.5;
}

.trip-card-days {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: var(--space-sm);
}

.trip-day-chip {
  padding: 2px 8px;
  background: oklch(0 0 0 / 0.04);
  border-radius: 6px;
  font-size: var(--fs-xs);
  color: var(--muted);
}

.trip-card-cost {
  font-size: var(--fs-sm);
  color: var(--primary);
  font-weight: 600;
}

/* ── Phase 2: Enrichment Badges ── */
.trip-card-enrich {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.enrich-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  white-space: nowrap;
}

/* 富化徽章 — 品牌 token 12% wash（替换原 Material 硬编码色） */
.enrich-badge.weather { background: oklch(0.55 0.14 160 / 0.1); color: var(--brand-jade); }
.enrich-badge.food { background: oklch(0.58 0.18 80 / 0.12); color: var(--brand-amber-hover, var(--brand-amber)); }
.enrich-badge.heritage { background: oklch(0.47 0.22 25 / 0.08); color: var(--brand-red); }
.enrich-badge.hotel { background: oklch(0.15 0.01 25 / 0.06); color: var(--text-secondary); }

/* ====== 美食卡片 ====== */
.food-cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  max-width: 480px;
}

.food-summary {
  font-size: var(--fs-sm);
  color: var(--muted);
  font-style: italic;
  padding: var(--space-xs) 0;
}

.food-card {
  display: flex;
  gap: var(--space-md);
  background: var(--surface);
  border: 1px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  padding: var(--space-md);
  box-shadow: 0 1px 6px oklch(0 0 0 / 0.03);
}

.food-card-img {
  width: 72px;
  height: 72px;
  border-radius: 8px;
  object-fit: cover;
  flex-shrink: 0;
}

.food-card-info { flex: 1; min-width: 0; }

.food-card-name {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 4px;
}

.food-card-reason {
  font-size: var(--fs-xs);
  color: var(--muted);
  line-height: 1.4;
}

/* Input */
.chat-input-bar { padding: var(--space-md) var(--space-lg); border-top: 1px solid oklch(0 0 0 / 0.06); background: var(--bg); }

/* 生成中：发送钮切换成停止钮 */
.stop-btn { color: var(--brand-red); font-weight: 600; }

/* 意图导航按钮 — 多意图，主次分明 */
.intent-nav {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  padding-top: var(--space-xs);
}
/* 主要意图按钮 — 红色渐变实心 */
.intent-nav .is-primary-intent {
  background: linear-gradient(135deg, var(--brand-red) 0%, oklch(0.50 0.22 25) 100%);
  border: none;
  color: #fff;
  font-weight: 600;
  font-size: var(--fs-sm);
  padding: 10px 24px;
  transition: transform 0.2s, box-shadow 0.2s;
}
.intent-nav .is-primary-intent:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px oklch(0.42 0.20 25 / 0.3);
}
/* 次要意图按钮 — 红色边框描边 */
.intent-nav .is-secondary-intent {
  background: transparent;
  border: 1.5px solid var(--brand-red);
  color: var(--brand-red);
  font-weight: 500;
  font-size: var(--fs-sm);
  padding: 9px 20px;
  transition: background 0.2s, transform 0.2s;
}
.intent-nav .is-secondary-intent:hover {
  background: oklch(0.42 0.20 25 / 0.06);
  transform: translateY(-1px);
}

@media (max-width: 767px) {
  /* 侧栏隐藏，历史会话改由头部按钮 → 左侧抽屉进入 */
  .chat-sidebar { display: none; }
  .mobile-sessions-btn, .mobile-new-btn { display: inline-flex; }

  /* 高度改 dvh 基准（地址栏安全），输入条避开 home bar */
  .chat-page { height: calc(100dvh - 64px); }
  .chat-input-bar {
    padding-bottom: calc(var(--space-md) + env(safe-area-inset-bottom));
  }

  /* 欢迎页建议 chips 横滑单行 */
  .suggestions {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    max-width: 100%;
    justify-content: flex-start;
    padding-bottom: var(--space-xs);
  }
  .suggestions .tea-pill { flex-shrink: 0; }

  .message { max-width: 92%; }
  .trip-cards, .food-cards { max-width: 100%; }
}
/* 注：抽屉插槽内容直接复用上方 .sidebar-header / .session-list 的 scoped 规则
   （el-drawer teleport 后插槽元素仍带 data-v 作用域属性） */
</style>
