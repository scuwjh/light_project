<template>
  <div class="workflow-steps">
    <el-steps :active="activeStep" :process-status="processStatus" align-center>
      <el-step
        title="创建任务"
        description="配置评估任务和参数"
        :icon="CreateTaskIcon"
      />
      <el-step
        title="模型判别"
        description="使用AI模型自动评分"
        :icon="JudgeIcon"
      />
      <el-step
        title="人工审查"
        description="人工标注和校验"
        :icon="AnnotationIcon"
      />
      <el-step
        title="生成评估"
        description="汇总结果生成报告"
        :icon="ReportIcon"
      />
    </el-steps>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import {
  DocumentAdd as CreateTaskIcon,
  MagicStick as JudgeIcon,
  EditPen as AnnotationIcon,
  DocumentCopy as ReportIcon
} from '@element-plus/icons-vue'

const props = defineProps({
  // 当前激活的步骤 (0-3)
  active: {
    type: Number,
    default: 0,
    validator: (value) => value >= 0 && value <= 4
  },
  // 步骤状态: process / wait / finish / error / success
  status: {
    type: String,
    default: 'process',
    validator: (value) => ['process', 'wait', 'finish', 'error', 'success'].includes(value)
  }
})

const activeStep = computed(() => props.active)
const processStatus = computed(() => props.status)
</script>

<style scoped>
.workflow-steps {
  padding: 20px 0;
  background-color: #fff;
  border-radius: 4px;
}

:deep(.el-step__title) {
  font-size: 14px;
  font-weight: 500;
}

:deep(.el-step__description) {
  font-size: 12px;
  color: #909399;
}

:deep(.el-step__icon) {
  width: 36px;
  height: 36px;
}
</style>
