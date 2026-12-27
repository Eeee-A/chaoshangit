/**
 * 视口媒体查询 composable — 与 global.css 断点契约保持一致
 *
 * 断点契约（新增代码统一使用）：
 *   1023px — 平板 / 导航折叠
 *   767px  — 手机主断点（useIsMobile 用此值）
 *   639px  — 仅限 masonry 网格及其卡片配套
 */
import { ref, onMounted, onUnmounted } from 'vue'

export function useMediaQuery(query) {
  const matches = ref(
    typeof window !== 'undefined' ? window.matchMedia(query).matches : false
  )
  let mql = null
  const handler = (e) => { matches.value = e.matches }

  onMounted(() => {
    mql = window.matchMedia(query)
    matches.value = mql.matches
    // Safari <14 / 旧 WebView 只有 addListener
    if (mql.addEventListener) mql.addEventListener('change', handler)
    else mql.addListener(handler)
  })
  onUnmounted(() => {
    if (!mql) return
    if (mql.removeEventListener) mql.removeEventListener('change', handler)
    else mql.removeListener(handler)
  })

  return matches
}

/** 手机端判定 — 与 global.css 的 767px 手机断点保持一致 */
export function useIsMobile() {
  return useMediaQuery('(max-width: 767px)')
}
