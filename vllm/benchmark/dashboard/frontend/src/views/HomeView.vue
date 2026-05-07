<template>
  <div class="home-view">
    <el-page-header title="实验结果浏览" content="主页" />

    <div v-if="loading" class="page-loading">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>正在加载实验列表...</span>
    </div>

    <div v-else class="experiments-section">
      <el-collapse v-model="activeNames">
        <el-collapse-item
          v-for="exp in experiments"
          :key="exp"
          :name="exp"
        >
          <template #title>
            <div class="collapse-title">
              <el-icon><FolderOpened /></el-icon>
              <span class="exp-name">{{ exp }}</span>
              <el-tag size="small" type="info">展开查看子目录</el-tag>
            </div>
          </template>
          <ExperimentPanel :experiment-name="exp" />
        </el-collapse-item>
      </el-collapse>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { Loading, FolderOpened } from '@element-plus/icons-vue'
import { getExperiments } from '../api.js'
import ExperimentPanel from '../components/ExperimentPanel.vue'

const loading = ref(false)
const experiments = ref([])
const activeNames = ref([])

async function fetchExperiments() {
  loading.value = true
  try {
    const data = await getExperiments()
    experiments.value = data.experiments || []
    if (experiments.value.length > 0) {
      activeNames.value = [experiments.value[0]]
    }
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

onMounted(fetchExperiments)
</script>

<style scoped>
.home-view {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.page-loading {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 40px 0;
  color: #909399;
  justify-content: center;
}
.experiments-section {
  background: #fff;
  padding: 16px;
  border-radius: 8px;
}
.collapse-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 600;
  font-size: 15px;
}
.exp-name {
  color: #303133;
}
</style>
