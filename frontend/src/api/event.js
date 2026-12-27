import api from './request'

export const eventApi = {
  list(params, signal) { return api.get('/events', { params, signal }) },
  detail(id, signal) { return api.get(`/events/${id}`, { signal }) },
}

export default eventApi
