<template>
  <el-card shadow="hover" class="subdir-card" body-style="padding: 12px 16px;">
    <div class="subdir-header">
      <el-tooltip :content="subdir.name" placement="top" :show-after="300">
        <div class="subdir-name">{{ subdir.name }}</div>
      </el-tooltip>
    </div>
    <div class="file-list">
      <div v-for="file in jsonFiles" :key="file" class="file-item">
        <el-tag size="small" type="info" effect="plain">{{ file }}</el-tag>
        <el-button size="small" @click="openJson(file)">查看 JSON</el-button>
        <el-button size="small" type="primary" @click="openDashboard(file)">仪表盘</el-button>
      </div>
    </div>
  </el-card>

  <JsonViewerDialog
    v-model:visible="jsonDialogVisible"
    :title="jsonTitle"
    :data="jsonData"
  />

  <MetricDashboard
    v-model:visible="dashboardVisible"
    :title="dashboardTitle"
    :data="dashboardData"
    :experiment-name="experimentName"
  />
</template>

<script setup>
import { computed, ref } from 'vue'
import { getJsonFile } from '../api.js'
import JsonViewerDialog from './JsonViewerDialog.vue'
import MetricDashboard from './MetricDashboard.vue'

const props = defineProps({
  experimentName: { type: String, required: true },
  subdir: { type: Object, required: true }
})

const jsonFiles = computed(() => {
  return (props.subdir.files || []).filter(f => f.endsWith('.json'))
})

const jsonDialogVisible = ref(false)
const jsonTitle = ref('')
const jsonData = ref(null)

const dashboardVisible = ref(false)
const dashboardTitle = ref('')
const dashboardData = ref(null)

async function openJson(file) {
  jsonTitle.value = `${props.experimentName} / ${props.subdir.name} / ${file}`
  try {
    jsonData.value = await getJsonFile(props.experimentName, props.subdir.name, file)
    jsonDialogVisible.value = true
  } catch (e) {
    console.error(e)
  }
}

async function openDashboard(file) {
  dashboardTitle.value = `${props.experimentName} / ${props.subdir.name} / ${file}`
  try {
    const raw = await getJsonFile(props.experimentName, props.subdir.name, file)
    dashboardData.value = Array.isArray(raw) ? raw[0] : raw
    dashboardVisible.value = true
  } catch (e) {
    console.error(e)
  }
}
</script>

<style scoped>
.subdir-card {
  border-radius: 8px;
}
.subdir-header {
  margin-bottom: 10px;
}
.subdir-name {
  font-weight: 600;
  font-size: 14px;
  color: #303133;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 600px;
}
.file-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.file-item {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
</style>
