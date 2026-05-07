<template>
  <div class="workflow-overview">
    <el-card>
      <template #header>
        <div class="card-header">
          <h2>评估工作流程</h2>
          <el-button-group>
            <el-button
              v-for="step in 4"
              :key="step"
              :type="currentStep === step - 1 ? 'primary' : 'default'"
              @click="currentStep = step - 1"
            >
              步骤 {{ step }}
            </el-button>
          </el-button-group>
        </div>
      </template>

      <!-- Workflow Steps -->
      <WorkflowSteps :active="currentStep" :status="stepStatus" />

      <!-- Step Content -->
      <div class="step-content">
        <el-card v-if="currentStep === 0" shadow="never">
          <template #header>
            <h3>步骤 1: 创建任务</h3>
          </template>
          <div class="step-description">
            <el-icon class="step-icon"><DocumentAdd /></el-icon>
            <div class="description-text">
              <p class="main-text">配置评估任务和参数</p>
              <ul class="task-list">
                <li>定义任务名称和描述</li>
                <li>选择或导入评估上下文（Contexts）</li>
                <li>选择判别器（Judgers）</li>
                <li>配置JSON输出格式和评分字段</li>
                <li>设置任务标签</li>
              </ul>
              <el-button type="primary" @click="goToTaskManagement">
                前往任务管理
              </el-button>
            </div>
          </div>
        </el-card>

        <el-card v-if="currentStep === 1" shadow="never">
          <template #header>
            <h3>步骤 2: 模型判别</h3>
          </template>
          <div class="step-description">
            <el-icon class="step-icon"><MagicStick /></el-icon>
            <div class="description-text">
              <p class="main-text">使用AI模型自动评分</p>
              <ul class="task-list">
                <li>系统根据配置的Judger调用大语言模型</li>
                <li>对每个Response进行自动评分</li>
                <li>生成评分和推理说明</li>
                <li>支持多个Judger并行评估</li>
                <li>结果自动保存到数据库</li>
              </ul>
              <el-alert
                title="提示"
                type="info"
                description="模型判别功能当前为演示模式，实际调用需要配置API密钥"
                :closable="false"
                show-icon
                style="margin-top: 15px"
              />
            </div>
          </div>
        </el-card>

        <el-card v-if="currentStep === 2" shadow="never">
          <template #header>
            <h3>步骤 3: 人工审查</h3>
          </template>
          <div class="step-description">
            <el-icon class="step-icon"><EditPen /></el-icon>
            <div class="description-text">
              <p class="main-text">人工标注和校验</p>
              <ul class="task-list">
                <li>查看AI模型的评估结果</li>
                <li>对评估结果进行人工审查和修正</li>
                <li>添加标注备注（Note）</li>
                <li>导入新的Response进行评估</li>
                <li>编辑和管理Response数据</li>
              </ul>
              <el-button type="primary" @click="goToAnnotation">
                前往人工标注
              </el-button>
            </div>
          </div>
        </el-card>

        <el-card v-if="currentStep === 3" shadow="never">
          <template #header>
            <h3>步骤 4: 生成评估</h3>
          </template>
          <div class="step-description">
            <el-icon class="step-icon"><DocumentCopy /></el-icon>
            <div class="description-text">
              <p class="main-text">汇总结果生成报告</p>
              <ul class="task-list">
                <li>统计各Judger的评分分布</li>
                <li>计算平均分、中位数等统计指标</li>
                <li>生成可视化图表</li>
                <li>导出评估报告（JSON/CSV/PDF）</li>
                <li>对比不同Judger的评估差异</li>
              </ul>
              <el-alert
                title="开发中"
                type="warning"
                description="报告生成功能正在开发中，敬请期待"
                :closable="false"
                show-icon
                style="margin-top: 15px"
              />
            </div>
          </div>
        </el-card>
      </div>

      <!-- Navigation Buttons -->
      <div class="step-navigation">
        <el-button
          :disabled="currentStep === 0"
          @click="currentStep--"
        >
          上一步
        </el-button>
        <el-button
          type="primary"
          :disabled="currentStep === 3"
          @click="currentStep++"
        >
          下一步
        </el-button>
      </div>
    </el-card>

    <!-- Quick Start Guide -->
    <el-card style="margin-top: 20px">
      <template #header>
        <h3>快速开始指南</h3>
      </template>
      <el-timeline>
        <el-timeline-item timestamp="步骤 1" placement="top">
          <el-card>
            <h4>创建评估任务</h4>
            <p>前往任务管理页面，点击"Create Task"按钮，填写任务信息并选择Judgers</p>
          </el-card>
        </el-timeline-item>
        <el-timeline-item timestamp="步骤 2" placement="top">
          <el-card>
            <h4>导入Response数据</h4>
            <p>在人工标注页面，选择任务后，导入需要评估的Response数据</p>
          </el-card>
        </el-timeline-item>
        <el-timeline-item timestamp="步骤 3" placement="top">
          <el-card>
            <h4>执行模型判别</h4>
            <p>选择Response后，点击Judge按钮，使用配置的Judger进行自动评分</p>
          </el-card>
        </el-timeline-item>
        <el-timeline-item timestamp="步骤 4" placement="top">
          <el-card>
            <h4>人工审查和修正</h4>
            <p>查看模型评分结果，进行人工审查，添加备注，必要时修改评分</p>
          </el-card>
        </el-timeline-item>
      </el-timeline>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  DocumentAdd,
  MagicStick,
  EditPen,
  DocumentCopy
} from '@element-plus/icons-vue'
import WorkflowSteps from '@/components/WorkflowSteps.vue'

const router = useRouter()
const currentStep = ref(0)
const stepStatus = ref('process')

const goToTaskManagement = () => {
  router.push({ name: 'TaskManagement' })
}

const goToAnnotation = () => {
  router.push({ name: 'ManualAnnotation' })
}
</script>

<style scoped>
.workflow-overview {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}

.step-content {
  margin: 30px 0;
  min-height: 300px;
}

.step-description {
  display: flex;
  gap: 20px;
  padding: 20px;
}

.step-icon {
  font-size: 48px;
  color: #409eff;
  flex-shrink: 0;
}

.description-text {
  flex: 1;
}

.main-text {
  font-size: 16px;
  font-weight: 500;
  margin-bottom: 15px;
  color: #303133;
}

.task-list {
  list-style: none;
  padding: 0;
  margin: 0 0 20px 0;
}

.task-list li {
  padding: 8px 0;
  padding-left: 20px;
  position: relative;
  color: #606266;
  line-height: 1.6;
}

.task-list li::before {
  content: '•';
  position: absolute;
  left: 0;
  color: #409eff;
  font-weight: bold;
}

.step-navigation {
  display: flex;
  justify-content: center;
  gap: 20px;
  padding-top: 20px;
  border-top: 1px solid #ebeef5;
}

:deep(.el-timeline-item__wrapper) {
  padding-left: 30px;
}

:deep(.el-timeline-item__timestamp) {
  font-weight: 600;
  color: #409eff;
}
</style>
