import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

export const useUserStore = defineStore('user', () => {
  // JWT 通过 HttpOnly Cookie 下发，前端无法读取 token
  // 仅保存非敏感用户信息用于 UI 展示（昵称/头像/角色）

  let savedUser = null
  try {
    const raw = localStorage.getItem('user')
    if (raw) savedUser = JSON.parse(raw)
  } catch { /* ignore parse error */ }
  const user = ref(savedUser)

  const isLoggedIn = computed(() => !!user.value)
  const isAdmin = computed(() => user.value?.role === 'admin')

  function setAuth(newToken, newUser) {
    // token 参数保留以兼容旧代码，实际由 HttpOnly Cookie 管理
    user.value = newUser
    if (newUser) {
      localStorage.setItem('user', JSON.stringify(newUser))
    }
  }

  async function logout() {
    try {
      // 直接使用 axios 避免与 @/api/request 的循环依赖
      await axios.post(
        (import.meta.env.VITE_API_BASE || '/api/v1') + '/auth/logout',
        {},
        { withCredentials: true },
      )
    } catch {
      // 即使网络失败也要清除本地状态
    }
    user.value = null
    localStorage.removeItem('user')
    // 清除聊天相关 localStorage，防止下个用户复用同一 session_id
    localStorage.removeItem('chat_session_id')
    localStorage.removeItem('guest_chat_sessions')
    localStorage.removeItem('guest_last_session_id')
  }

  return { user, isLoggedIn, isAdmin, setAuth, logout }
})
