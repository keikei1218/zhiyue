import { defineStore } from 'pinia'

// 智约管理后台 用户状态（M1-4 接入真实登录态；M1-5 补充角色展示）
// token 与用户信息持久化到 localStorage，支持刷新后登录态恢复。
//
// 安全边界：
// - 这里保存的 role 是后端返回的「主角色」，仅用于界面菜单展示与路由跳转引导。
// - 后端才是最终权限判定方；前端不据此对业务数据做任何授权。
const TOKEN_KEY = 'zhiyue_token'
const USER_KEY = 'zhiyue_user'

function readStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem(TOKEN_KEY) || '',
    userInfo: readStoredUser(),
  }),
  getters: {
    isLoggedIn: (state) => !!state.token,
    displayName: (state) => state.userInfo?.name || state.userInfo?.student_no || '',
    // 主角色（后端返回，仅展示）；无则空串。
    role: (state) => state.userInfo?.role || '',
    // 是否持有某角色（仅用于前端展示判断，非授权）。
    hasRole: (state) => (role) => state.userInfo?.role === role,
  },
  actions: {
    setToken(token) {
      this.token = token
      if (token) {
        localStorage.setItem(TOKEN_KEY, token)
      } else {
        localStorage.removeItem(TOKEN_KEY)
      }
    },
    setUserInfo(info) {
      this.userInfo = info
      if (info) {
        localStorage.setItem(USER_KEY, JSON.stringify(info))
      } else {
        localStorage.removeItem(USER_KEY)
      }
    },
    // 登录成功：写入 token 与用户信息
    setLoginResult(data) {
      this.setToken(data.token)
      this.setUserInfo(data.user || null)
    },
    // 退出登录：清除本地认证状态
    logout() {
      this.setToken('')
      this.setUserInfo(null)
    },
  },
})
