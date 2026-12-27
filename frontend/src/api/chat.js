import api from './request'

export const chatApi = {
  /** 获取会话历史列表 */
  history() { return api.get('/chat/history') },

  /** 获取某个会话的消息记录 */
  session(sessionId) { return api.get(`/chat/history/${sessionId}`) },
}

export default chatApi
