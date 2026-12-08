// 智约管理后台 角色与菜单/路由权限配置（M1-5）
//
// 重要安全边界（M1-1 V1.2 / M1-3 已确认）：
// - 本文件的角色与菜单映射仅用于「前端界面展示控制」，改善用户体验。
// - 后端才是最终权限判定方：任何接口调用仍由后端基于数据库真实角色集合校验，
//   前端隐藏菜单 ≠ 安全控制，绝不能仅依赖本配置进行授权。
// - 角色常量与后端 app/core/scopes.py 保持一致。
// - 当前后端 GET /api/users/me 仅返回单一主角色 role（契约 2.2 冻结字段），
//   尚不返回完整角色集合 roles（契约待确认项），故前端菜单按主角色展示。

export const ROLE_STUDENT = 'STUDENT'
export const ROLE_VENUE_ADMIN = 'VENUE_ADMIN'
export const ROLE_COLLEGE_ADMIN = 'COLLEGE_ADMIN'

// 主角色优先级（与后端 scopes.primary_role 一致，仅展示用）。
export const ROLE_PRIORITY = [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN, ROLE_STUDENT]

// 菜单项定义：与路由一一对应；roles 声明可见角色。
// 角色归属依据 API_CONTRACT_V1.md 第 13 节接口清单的「主要角色」列，
// 不自行扩大角色权限。尚未进入开发阶段的模块使用占位页（明确标注未开放）。
export const MENU_ITEMS = [
  {
    path: '/home',
    title: '首页',
    icon: 'HomeFilled',
    roles: [ROLE_STUDENT, ROLE_VENUE_ADMIN, ROLE_COLLEGE_ADMIN],
  },
  {
    path: '/venues',
    title: '场地管理',
    icon: 'OfficeBuilding',
    // 契约：场地列表/详情「管理员」，新增/停用「学院管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
  {
    path: '/bookings',
    title: '预约管理',
    icon: 'Calendar',
    // 契约：待审批/预约列表/审批「管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
  {
    path: '/users',
    title: '用户管理',
    icon: 'User',
    // 契约：用户列表/调整角色/停权「学院管理员」。
    roles: [ROLE_COLLEGE_ADMIN],
  },
  {
    path: '/no-shows',
    title: '爽约名单',
    icon: 'Warning',
    // 契约：爽约名单「管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
  {
    path: '/appeals',
    title: '申诉审核',
    icon: 'Document',
    // 契约：审核申诉「管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
  {
    path: '/stats',
    title: '数据统计',
    icon: 'DataAnalysis',
    // 契约：利用率统计「管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
  {
    path: '/logs',
    title: '操作日志',
    icon: 'List',
    // 契约：操作日志「管理员」。
    roles: [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN],
  },
]

// 根据主角色过滤可见菜单。
export function filterMenuByRole(role) {
  if (!role) return []
  return MENU_ITEMS.filter((item) => item.roles.includes(role))
}
