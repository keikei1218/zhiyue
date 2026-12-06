<template>
  <div class="login-page">
    <el-card class="login-card" shadow="always">
      <div class="login-title">智约 · 管理后台</div>
      <div class="login-subtitle">校园共享空间预约平台</div>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="0">
        <el-form-item prop="username">
          <el-input v-model="form.username" placeholder="请输入账号" :prefix-icon="User" />
        </el-form-item>
        <el-form-item prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            show-password
            :prefix-icon="Lock"
            @keyup.enter="onSubmit"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" class="login-btn" :loading="loading" @click="onSubmit">
            登录
          </el-button>
        </el-form-item>
      </el-form>
      <!-- Mock 提示：当前登录为界面布局演示，暂不接入真实认证（M1 阶段实现） -->
      <div class="mock-tip">Mock 演示：登录逻辑将在身份权限模块接入</div>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'

const router = useRouter()
const formRef = ref(null)
const loading = ref(false)

const form = reactive({
  username: '',
  password: '',
})

const rules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

function onSubmit() {
  formRef.value?.validate((valid) => {
    if (!valid) return
    // Mock：暂不接入真实登录认证，仅跳转首页演示
    loading.value = true
    setTimeout(() => {
      loading.value = false
      ElMessage.success('登录成功（Mock）')
      router.push('/')
    }, 400)
  })
}
</script>

<style scoped>
.login-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #1f6feb 0%, #3b8cff 100%);
}
.login-card {
  width: 380px;
  padding: 12px 8px;
}
.login-title {
  font-size: 22px;
  font-weight: 600;
  text-align: center;
  color: #1f2d3d;
}
.login-subtitle {
  font-size: 13px;
  text-align: center;
  color: #8492a6;
  margin: 6px 0 24px;
}
.login-btn {
  width: 100%;
}
.mock-tip {
  margin-top: 8px;
  font-size: 12px;
  color: #e6a23c;
  text-align: center;
}
</style>
