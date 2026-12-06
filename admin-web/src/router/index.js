import { createRouter, createWebHistory } from 'vue-router'

// 智约管理后台路由壳（第一阶段基础工程）
// 登录页独立于主布局；业务页面后续按模块接入。
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/login/index.vue'),
    meta: { title: '登录' },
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
        meta: { title: '首页' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 路由守卫：预留登录态校验（暂不接入真实认证，M1 阶段启用）
router.beforeEach((to, _from, next) => {
  document.title = to.meta.title ? `${to.meta.title} · 智约管理后台` : '智约管理后台'
  next()
})

export default router
