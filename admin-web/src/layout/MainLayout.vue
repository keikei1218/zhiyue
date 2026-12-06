<template>
  <el-container class="layout">
    <el-aside width="220px" class="aside">
      <div class="logo">智约 · 管理后台</div>
      <el-menu :default-active="$route.path" router background-color="#1f2d3d" text-color="#c0ccda" active-text-color="#409eff">
        <el-menu-item index="/home">
          <el-icon><HomeFilled /></el-icon>
          <span>首页</span>
        </el-menu-item>
        <!-- 后续业务菜单（场地/预约/用户/签到/信用/统计）在对应模块接入时加入 -->
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <div class="header-title">智约校园共享空间预约平台</div>
        <div class="header-right">
          <span class="username">管理员（Mock）</span>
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
import { useRouter } from 'vue-router'
import { HomeFilled } from '@element-plus/icons-vue'

const router = useRouter()

function onLogout() {
  // Mock：退出仅跳转登录页，M1 阶段接入真实清除登录态
  router.push('/login')
}
</script>

<style scoped>
.layout {
  height: 100%;
}
.aside {
  background: #1f2d3d;
}
.logo {
  height: 56px;
  line-height: 56px;
  text-align: center;
  color: #fff;
  font-weight: 600;
  font-size: 16px;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #e4e7ed;
  background: #fff;
}
.header-title {
  font-size: 15px;
  color: #1f2d3d;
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
  background: #f5f7fa;
}
</style>
