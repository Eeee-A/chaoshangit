import api from './request'

export const dashboardApi = {
  weather(params) { return api.get('/dashboard/weather', { params }) },
  crowd(params) { return api.get('/dashboard/crowd', { params }) },
}

export default dashboardApi
