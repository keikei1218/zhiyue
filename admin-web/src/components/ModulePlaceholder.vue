<template>
  <div class="placeholder">
    <el-result icon="info" :title="title" :sub-title="subtitle">
      <template #extra>
        <el-tag type="warning">模块尚未开放</el-tag>
      </template>
    </el-result>
  </div>
</template>

<script setup>
// 业务模块占位页：用于 M1-5 阶段尚未进入开发阶段的模块。
// 仅提供路由入口与「未开放」提示，不使用 Mock 数据伪装真实业务功能。
defineProps({
  title: { type: String, default: '功能建设中' },
  subtitle: { type: String, default: '该模块将在后续阶段接入，敬请期待。' },
})
</script>

<style scoped>
.placeholder {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fff;
}
</style>
