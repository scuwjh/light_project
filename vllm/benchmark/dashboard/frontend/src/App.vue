<template>
  <div class="app-wrapper">
    <el-header class="app-header">
      <div class="header-inner">
        <div class="brand">
          <el-icon :size="24"><DataLine /></el-icon>
          <span class="brand-text">vLLM Benchmark Dashboard</span>
        </div>
        <el-menu
          :default-active="activeIndex"
          mode="horizontal"
          router
          class="nav-menu"
          background-color="#409eff"
          text-color="#fff"
          active-text-color="#ffd04b"
        >
          <el-menu-item index="/">
            <el-icon><HomeFilled /></el-icon>
            <span>实验结果</span>
          </el-menu-item>
          <el-menu-item index="/compare">
            <el-icon><TrendCharts /></el-icon>
            <span>Dashboard 对比</span>
          </el-menu-item>
        </el-menu>
      </div>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { DataLine, HomeFilled, TrendCharts } from '@element-plus/icons-vue'

const route = useRoute()
const activeIndex = computed(() => route.path)
</script>

<style scoped>
.app-wrapper {
  min-height: 100vh;
  background: #f5f7fa;
}
.app-header {
  background: #409eff;
  padding: 0;
  height: 60px;
}
.header-inner {
  max-width: 1400px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 100%;
  padding: 0 16px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #fff;
  font-size: 18px;
  font-weight: 600;
}
.nav-menu {
  border-bottom: none;
}
.app-main {
  max-width: 1400px;
  margin: 0 auto;
  padding: 20px 16px;
}
</style>
