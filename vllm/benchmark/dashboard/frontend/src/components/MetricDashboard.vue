<template>
  <el-drawer
    v-model="visible"
    :title="title || '仪表盘'"
    size="65%"
    destroy-on-close
  >
    <div v-if="data" class="metric-dashboard">
      <!-- 元数据 -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><InfoFilled /></el-icon>
            <span>元数据</span>
          </div>
        </template>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="date">{{ fmt(data.date) }}</el-descriptions-item>
          <el-descriptions-item label="model_id">{{ fmt(data.model_id) }}</el-descriptions-item>
          <el-descriptions-item label="endpoint_type">{{ fmt(data.endpoint_type) }}</el-descriptions-item>
          <el-descriptions-item label="backend">{{ fmt(data.backend) }}</el-descriptions-item>
          <el-descriptions-item label="run_number">{{ fmt(data.run_number) }}</el-descriptions-item>
          <el-descriptions-item v-if="parsedMeta.modelName" label="模型名称">{{ parsedMeta.modelName }}</el-descriptions-item>
          <el-descriptions-item v-if="parsedMeta.vllmVersion" label="vLLM 版本">{{ parsedMeta.vllmVersion }}</el-descriptions-item>
          <el-descriptions-item v-if="parsedMeta.gpuName" label="GPU 型号">{{ parsedMeta.gpuName }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- Result Metrics -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><TrendCharts /></el-icon>
            <span>Result Metrics</span>
          </div>
        </template>
        <h4 class="sub-title">吞吐与完成度</h4>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="duration">{{ fmt(data.duration) }}</el-descriptions-item>
          <el-descriptions-item label="completed">{{ fmt(data.completed) }}</el-descriptions-item>
          <el-descriptions-item label="failed">{{ fmt(data.failed) }}</el-descriptions-item>
          <el-descriptions-item label="request_throughput">{{ fmt(data.request_throughput) }}</el-descriptions-item>
          <el-descriptions-item label="request_goodput">{{ fmt(data.request_goodput) }}</el-descriptions-item>
          <el-descriptions-item label="output_throughput">{{ fmt(data.output_throughput) }}</el-descriptions-item>
          <el-descriptions-item label="total_token_throughput">{{ fmt(data.total_token_throughput) }}</el-descriptions-item>
          <el-descriptions-item label="max_output_tokens_per_s">{{ fmt(data.max_output_tokens_per_s) }}</el-descriptions-item>
          <el-descriptions-item label="max_concurrent_requests">{{ fmt(data.max_concurrent_requests) }}</el-descriptions-item>
          <el-descriptions-item label="rtfx">{{ fmt(data.rtfx) }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sub-title">TTFT</h4>
        <el-descriptions :column="4" border>
          <el-descriptions-item label="mean_ttft_ms">{{ fmt(data.mean_ttft_ms) }}</el-descriptions-item>
          <el-descriptions-item label="median_ttft_ms">{{ fmt(data.median_ttft_ms) }}</el-descriptions-item>
          <el-descriptions-item label="std_ttft_ms">{{ fmt(data.std_ttft_ms) }}</el-descriptions-item>
          <el-descriptions-item label="p99_ttft_ms">{{ fmt(data.p99_ttft_ms) }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sub-title">TPOT</h4>
        <el-descriptions :column="4" border>
          <el-descriptions-item label="mean_tpot_ms">{{ fmt(data.mean_tpot_ms) }}</el-descriptions-item>
          <el-descriptions-item label="median_tpot_ms">{{ fmt(data.median_tpot_ms) }}</el-descriptions-item>
          <el-descriptions-item label="std_tpot_ms">{{ fmt(data.std_tpot_ms) }}</el-descriptions-item>
          <el-descriptions-item label="p99_tpot_ms">{{ fmt(data.p99_tpot_ms) }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sub-title">ITL</h4>
        <el-descriptions :column="4" border>
          <el-descriptions-item label="mean_itl_ms">{{ fmt(data.mean_itl_ms) }}</el-descriptions-item>
          <el-descriptions-item label="median_itl_ms">{{ fmt(data.median_itl_ms) }}</el-descriptions-item>
          <el-descriptions-item label="std_itl_ms">{{ fmt(data.std_itl_ms) }}</el-descriptions-item>
          <el-descriptions-item label="p99_itl_ms">{{ fmt(data.p99_itl_ms) }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sub-title">E2EL</h4>
        <el-descriptions :column="4" border>
          <el-descriptions-item label="mean_e2el_ms">{{ fmt(data.mean_e2el_ms) }}</el-descriptions-item>
          <el-descriptions-item label="median_e2el_ms">{{ fmt(data.median_e2el_ms) }}</el-descriptions-item>
          <el-descriptions-item label="std_e2el_ms">{{ fmt(data.std_e2el_ms) }}</el-descriptions-item>
          <el-descriptions-item label="p99_e2el_ms">{{ fmt(data.p99_e2el_ms) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- GPU -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><Cpu /></el-icon>
            <span>GPU 相关参数</span>
          </div>
        </template>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="tensor_parallel_size">{{ fmt(data.tensor_parallel_size) }}</el-descriptions-item>
          <el-descriptions-item label="gpu_memory_utilization">{{ fmt(data.gpu_memory_utilization) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- Dataset -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><Document /></el-icon>
            <span>Dataset 相关参数</span>
          </div>
        </template>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="dataset_name">{{ fmt(data.dataset_name) }}</el-descriptions-item>
          <el-descriptions-item label="random_input_len">{{ fmt(data.random_input_len) }}</el-descriptions-item>
          <el-descriptions-item label="random_output_len">{{ fmt(data.random_output_len) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- Concurrency -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><Connection /></el-icon>
            <span>并发相关参数</span>
          </div>
        </template>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="max_concurrency">{{ fmt(data.max_concurrency) }}</el-descriptions-item>
          <el-descriptions-item label="request_rate">{{ fmt(data.request_rate) }}</el-descriptions-item>
          <el-descriptions-item label="num_prompts">{{ fmt(data.num_prompts) }}</el-descriptions-item>
          <el-descriptions-item label="num_warmups">{{ fmt(data.num_warmups) }}</el-descriptions-item>
          <el-descriptions-item label="burstiness">{{ fmt(data.burstiness) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- Quantization -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><ScaleToOriginal /></el-icon>
            <span>量化相关参数</span>
          </div>
        </template>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="quantization">{{ fmt(data.quantization) }}</el-descriptions-item>
          <el-descriptions-item label="kv_cache_dtype">{{ fmt(data.kv_cache_dtype) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- Other Serve -->
      <el-card class="metric-card" shadow="never">
        <template #header>
          <div class="card-header">
            <el-icon><SetUp /></el-icon>
            <span>其他 Serve 参数</span>
          </div>
        </template>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="enable_prefix_caching">{{ fmt(data.enable_prefix_caching) }}</el-descriptions-item>
          <el-descriptions-item label="enable_chunked_prefill">{{ fmt(data.enable_chunked_prefill) }}</el-descriptions-item>
          <el-descriptions-item label="enforce_eager">{{ fmt(data.enforce_eager) }}</el-descriptions-item>
          <el-descriptions-item label="max_num_seqs">{{ fmt(data.max_num_seqs) }}</el-descriptions-item>
        </el-descriptions>
      </el-card>
    </div>
  </el-drawer>
</template>

<script setup>
import { computed } from 'vue'
import { InfoFilled, TrendCharts, Cpu, Document, Connection, ScaleToOriginal, SetUp } from '@element-plus/icons-vue'

const props = defineProps({
  visible: { type: Boolean, required: true },
  title: { type: String, default: '' },
  data: { type: Object, default: () => null },
  experimentName: { type: String, default: '' }
})

const emit = defineEmits(['update:visible'])

const visible = computed({
  get: () => props.visible,
  set: (v) => emit('update:visible', v)
})

const parsedMeta = computed(() => {
  const name = props.experimentName
  const parts = name.split('__')
  if (parts.length >= 4 && parts[1]?.startsWith('vllm-')) {
    return {
      modelName: parts[0],
      vllmVersion: parts[1].replace('vllm-', ''),
      gpuName: parts[2]
    }
  }
  return {}
})

function fmt(val) {
  if (val === undefined || val === null) return '-'
  if (typeof val === 'boolean') return val ? 'True' : 'False'
  if (typeof val === 'number') {
    return Number.isInteger(val) ? val.toString() : val.toFixed(4).replace(/\.?0+$/, '')
  }
  return String(val)
}
</script>

<style scoped>
.metric-dashboard {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.metric-card {
  border-radius: 8px;
}
.card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
}
.sub-title {
  margin: 12px 0 8px;
  font-size: 14px;
  color: #606266;
  font-weight: 600;
}
</style>
