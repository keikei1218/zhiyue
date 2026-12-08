import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ROLE_STUDENT, ROLE_VENUE_ADMIN, ROLE_COLLEGE_ADMIN } from '@/config/roles'

// 智约管理后台路由（M1-5：接入角色访问控制）
// 登录页独立于主布局；业务页面后续按模块接入。
//
// 安全边界：meta.roles 仅用于前端「界面级」访问控制，改善用户体验；
// 真实的数据权限与授权由后端基于数据库角色集合校验，前端不据此授权。
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/login/index.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/error/403.vue'),
    meta: { title: '无权限' },
  },
  {
    path: '/',
    component: () => import('@/layout/MainLayout.vue'),
    redirect: '/home',
    children: [
      {
        path: 'home',
        name: 'home',
        component: () => import('@/views/home/index.vue'),
        meta: {
          title: '首页',
          roles: [ROLE_STUDENT, ROLE_VENUE_ADMIN, ROLE_COLLEGE_ADMIN],
        },
      },
      {
        path: 'venues',
        name: 'venues',
        component: () => import('@/views/venues/index.vue'),
        meta: { title: '场地管理', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
      {
        path: 'bookings',
        name: 'bookings',
        component: () => import('@/views/bookings/index.vue'),
        meta: { title: '预约管理', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
      {
        path: 'users',
        name: 'users',
        component: () => import('@/views/users/index.vue'),
        meta: { title: '用户管理', roles: [ROLE_COLLEGE_ADMIN] },
      },
      {
        path: 'no-shows',
        name: 'noShows',
        component: () => import('@/views/no-shows/index.vue'),
        meta: { title: '爽约名单', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
      {
        path: 'appeals',
        name: 'appeals',
        component: () => import('@/views/appeals/index.vue'),
        meta: { title: '申诉审核', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
      {
        path: 'stats',
        name: 'stats',
        component: () => import('@/views/stats/index.vue'),
        meta: { title: '数据统计', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
      {
        path: 'logs',
        name: 'logs',
        component: () => import('@/views/logs/index.vue'),
        meta: { title: '操作日志', roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN] },
      },
    ],
  },
  // 兜底：未匹配路由重定向首页
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 路由守卫：登录态 + 角色访问控制
router.beforeEach((to, _from, next) => {
  document.title = to.meta.title ? `${to.meta.title} · 智约管理后台` : '智约管理后台'

  const userStore = useUserStore()
  const token = userStore.token

  if (to.path === '/login') {
    // 已登录访问登录页 -> 跳转首页；否则放行。
    next(token ? '/' : undefined)
    return
  }

  // 未登录访问受保护页面 -> 跳转登录页。
  if (!token) {
    next('/login')
    return
  }

  // 已登录 + 角色访问控制（meta.roles 为空表示无需角色限制）。
  const requiredRoles = to.meta.roles
  if (requiredRoles && requiredRoles.length > 0) {
    const currentRole = userStore.role
    // 仅做界面级校验；无权限跳 403 页。
    if (!requiredRoles.includes(currentRole)) {
      next('/403')
      return
    }
  }

  next()
})

export default router
