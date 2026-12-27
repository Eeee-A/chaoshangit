/**
 * 新溪街道特色点位 API 客户端。
 */
import api from './request'

const BASE = '/xinqi'

export const xinqiApi = {
  /** 获取点位列表 */
  list(params, signal) { return api.get(`${BASE}/spots`, { params, signal }) },

  /** 获取点位详情 */
  detail(id, signal) { return api.get(`${BASE}/spots/${id}`, { signal }) },

  /** 获取点位图片画廊 */
  images(id, signal) { return api.get(`${BASE}/spots/${id}/images`, { signal }) },
}

export default xinqiApi
