import api from './request'

export const foodApi = {
  list(params, signal) { return api.get('/foods', { params, signal }) },
  detail(id, signal) { return api.get(`/foods/${id}`, { signal }) },
  categories(signal) { return api.get('/foods/categories', { signal }) },
  recommend(preference, signal) { return api.post('/foods/recommend', { preference }, { signal }) },
  images(id, signal) { return api.get(`/foods/${id}/images`, { signal }) },
}

export default foodApi
