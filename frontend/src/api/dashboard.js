import api from './request'

export const dashboardApi = {
  overview(signal) { return api.get('/dashboard/overview', { signal }) },
  weather(params, signal) { return api.get('/dashboard/weather', { params, signal }) },
  weatherGeo(params, signal) { return api.get('/dashboard/weather/geo', { params, signal }) },
}

export default dashboardApi
