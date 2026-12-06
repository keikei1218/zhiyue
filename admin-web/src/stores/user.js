import { defineStore } from 'pinia'

// 智约管理后台 用户状态（第一阶段骨架）
// 暂不接入真实登录认证；token 与用户信息在 M1 阶段由登录接口写入。
export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('zhiyue_token') || '',
    userInfo: null,
  }),
  getters: {
    isLoggedIn: (state) => !!state.token,
  },
  actions: {
    setToken(token) {
      this.token = token
      localStorage.setItem('zhiyue_token', token)
    },
    setUserInfo(info) {
      this.userInfo = info
    },
    logout() {
      this.token = ''
      this.userInfo = null
      localStorage.removeItem('zhiyue_token')
    },
  },
})
