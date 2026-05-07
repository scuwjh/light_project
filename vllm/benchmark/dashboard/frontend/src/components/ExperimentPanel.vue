<template>
  <div class="experiment-panel">
    <div class="experiment-meta">
      <el-tag v-if="parsed.modelName" type="primary" effect="dark">{{ parsed.modelName }}</el-tag>
      <el-tag v-if="parsed.vllmVersion" type="success" effect="dark">vLLM {{ parsed.vllmVersion }}</el-tag>
      <el-tag v-if="parsed.gpuName" type="warning" effect="dark">{{ parsed.gpuName }}</el-tag>
      <el-tag v-if="!parsed.modelName && !parsed.vllmVersion && !parsed.gpuName" type="info">{{ experimentName }}</el-tag>
    </div>
    <div v-if="loading" class="loading-box">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>
    <div v-else class="subdirs-list">
      <SubdirItem
        v-for="subdir in subdirs"
        :key="subdir.name"
        :experiment-name="experimentName"
        :subdir="subdir"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { Loading } from '@element-plus/icons-vue'
import { getSubdirs } from '../api.js'
import SubdirItem from './SubdirItem.vue'

const props = defineProps({
  experimentName: { type: String, required: true }
})

const loading = ref(false)
const subdirs = ref([])

const parsed = computed(() => {
  const name = props.experimentName
  const parts = name.split('__')
  if (parts.length >= 4 && parts[1]?.startsWith('vllm-')) {
    return {
      modelName: parts[0],
      vllmVersion: parts[1].replace('vllm-', ''),
      gpuName: parts[2],
      baseName: parts.slice(3).join('__')
    }
  }
  return {}
})

async function fetchSubdirs() {
  loading.value = true
  try {
    const data = await getSubdirs(props.experimentName)
    subdirs.value = data.subdirs || []
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

onMounted(fetchSubdirs)
</script>

<style scoped>
.experiment-panel {
  padding: 12px 0;
}
.experiment-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.loading-box {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #909399;
  padding: 16px 0;
}
.subdirs-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
