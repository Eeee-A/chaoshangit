import api from './request'

export const authApi = {
  sendCode(phone, captchaToken, purpose = 'register') {
    return api.post('/auth/send-code', { phone, captcha_token: captchaToken, purpose })
  },
  register(phone, code, password, nickname) {
    return api.post('/auth/register', { phone, code, password, nickname })
  },
  login(phone, password) {
    return api.post('/auth/login', { phone, password })
  },
  resetPassword(phone, code, newPassword) {
    return api.post('/auth/reset-password', { phone, code, new_password: newPassword })
  },
}

export default authApi
