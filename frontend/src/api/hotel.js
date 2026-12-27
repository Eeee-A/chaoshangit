import api from './request'

export const hotelApi = {
  list(params, signal) { return api.get('/hotels', { params, signal }) },
  detail(id, signal) { return api.get(`/hotels/${id}`, { signal }) },
}

export default hotelApi
