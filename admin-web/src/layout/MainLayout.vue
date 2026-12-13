<template>
  <el-container class="layout">
    <el-aside width="220px" class="aside">
      <div class="logo">智约 · 管理后台</div>
      <el-menu :default-active="$route.path" router background-color="#FFF9F1" text-color="#8C6A5C" active-text-color="#B8303A">
        <el-menu-item v-for="item in visibleMenus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <div class="header-title">智约校园共享空间预约平台</div>
        <div class="header-right">
          <span class="username">{{ displayName || '未登录' }}</span>
          <el-button link type="primary" @click="onLogout">退出</el-button>
        </div>
      </el-header>
      <el-main class="main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { filterMenuByRole } from '@/config/roles'

const router = useRouter()
const userStore = useUserStore()

const displayName = computed(() => userStore.displayName)

// 根据当前主角色过滤可见菜单（仅界面展示，真实授权由后端判定）。
const visibleMenus = computed(() => filterMenuByRole(userStore.role))

function onLogout() {
  // 清除本地登录态并跳转登录页
  userStore.logout()
  router.push('/login')
}
</script>

<style scoped>
.layout {
  height: 100%;
}
.aside {
  background: #fff9f1;
  border-right: 1px solid #eadbd0;
}
.logo {
  height: 56px;
  line-height: 56px;
  text-align: center;
  color: #b8303a;
  font-weight: 600;
  font-size: 16px;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #eadbd0;
  background: #fffdf9;
}
.header-title {
  font-size: 15px;
  color: #653d30;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.username {
  font-size: 13px;
  color: #606266;
}
.main {
  background: #fff9f1;
}
</style>
