import api from './request'

export const heritageApi = {
  list(params, signal) { return api.get('/heritages', { params, signal }) },
  detail(id, signal) { return api.get(`/heritages/${id}`, { signal }) },
  images(id, signal) { return api.get(`/heritages/${id}/images`, { signal }) },
}

export default heritageApi
