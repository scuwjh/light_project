<template>
  <el-config-provider :locale="locale">
    <el-container class="app-container">
      <el-header class="app-header">
        <div class="header-content">
          <el-icon class="logo-icon"><Monitor /></el-icon>
          <h1>评估管理系统</h1>
        </div>
      </el-header>

      <el-main class="app-main">
        <router-view />
      </el-main>

      <el-footer class="app-footer">
        <p>© 2024 评估管理系统</p>
      </el-footer>
    </el-container>
  </el-config-provider>
</template>

<script setup>
import { ref } from 'vue'
import { Monitor } from '@element-plus/icons-vue'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'

const locale = ref(zhCn)
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: 'Helvetica Neue', Helvetica, 'PingFang SC', 'Hiragino Sans GB',
    'Microsoft YaHei', '微软雅黑', Arial, sans-serif;
  background-color: #f5f7fa;
}

.app-container {
  min-height: 100vh;
}

.app-header {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
}

.header-content {
  display: flex;
  align-items: center;
  height: 100%;
  gap: 12px;
}

.header-content h1 {
  font-size: 20px;
  font-weight: 500;
}

.logo-icon {
  font-size: 28px;
}

.app-main {
  padding: 24px;
  max-width: 1200px;
  margin: 0 auto;
  width: 100%;
}

.app-footer {
  text-align: center;
  color: #909399;
  font-size: 14px;
  padding: 16px;
}
</style>
