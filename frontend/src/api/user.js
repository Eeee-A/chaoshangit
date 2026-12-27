import api from './request'

export const userApi = {
  getProfile() { return api.get('/user/profile') },
  updateProfile(data) { return api.put('/user/profile', data) },
  getFavorites(params) { return api.get('/user/favorites', { params }) },
  addFavorite(data) { return api.post('/user/favorites', data) },
  removeFavorite(id) { return api.delete(`/user/favorites/${id}`) },
  checkFavorite(params) { return api.get('/user/favorites/check', { params }) },
  changePassword(data) { return api.put('/user/password', data) },
  recordClick(data) { return api.post('/user/clicks', data) },
  getTripInterests() { return api.get('/user/interests/for-trip') },
}

export default userApi
