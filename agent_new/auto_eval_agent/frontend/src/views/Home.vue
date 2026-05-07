<template>
  <div class="home-page">
    <!-- 欢迎区域 -->
    <el-card class="welcome-card">
      <el-empty description="暂无评估任务">
        <el-button type="primary" size="large" @click="goToEvaluation">
          <el-icon><Plus /></el-icon>
          开始新评估
        </el-button>
      </el-empty>
    </el-card>

    <!-- 快速开始 -->
    <el-row :gutter="24" class="quick-start">
      <el-col :span="8">
        <el-card shadow="hover" class="step-card" @click="goToEvaluation">
          <div class="step-icon">
            <el-icon :size="40"><Document /></el-icon>
          </div>
          <h3>选择文件</h3>
          <p>上传或选择订单消息文件</p>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card shadow="hover" class="step-card">
          <div class="step-icon">
            <el-icon :size="40"><Setting /></el-icon>
          </div>
          <h3>选择规则</h3>
          <p>选择子项评估规则</p>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card shadow="hover" class="step-card">
          <div class="step-icon">
            <el-icon :size="40"><VideoPlay /></el-icon>
          </div>
          <h3>执行评估</h3>
          <p>发起评估并等待结果</p>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { Plus, Document, Setting, VideoPlay } from '@element-plus/icons-vue'

const router = useRouter()

const goToEvaluation = () => {
  router.push('/evaluation')
}
</script>

<style scoped>
.home-page {
  max-width: 1000px;
  margin: 0 auto;
}

.welcome-card {
  margin-bottom: 32px;
  text-align: center;
}

.quick-start {
  margin-top: 24px;
}

.step-card {
  text-align: center;
  cursor: pointer;
  transition: all 0.3s ease;
}

.step-card:hover {
  transform: translateY(-4px);
}

.step-icon {
  color: #667eea;
  margin-bottom: 16px;
}

.step-card h3 {
  margin-bottom: 8px;
  color: #303133;
}

.step-card p {
  color: #909399;
  font-size: 14px;
}
</style>
