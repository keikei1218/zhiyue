<template>
  <div class="home">
    <el-card shadow="never">
      <template #header>
        <span>欢迎使用智约管理后台</span>
      </template>
      <p>这里是第一阶段管理端基础工程的主布局首页。</p>
      <p class="tip">预约、签到、信用分等业务功能将在后续模块逐步接入。</p>
    </el-card>
  </div>
</template>

<script setup>
// 首页占位：仅作为主布局子路由的入口，展示路由壳可用性。
</script>

<style scoped>
.home {
  padding: 0;
}
.tip {
  color: #8492a6;
  font-size: 13px;
}
</style>
