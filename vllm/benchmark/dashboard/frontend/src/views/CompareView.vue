<template>
  <div class="compare-view">
    <el-page-header title="Dashboard 对比" content="多维度结果对比" />

    <el-card class="control-card" shadow="never">
      <el-form label-position="top">
        <el-form-item label="选择实验">
          <el-select
            v-model="selectedExperiment"
            placeholder="请选择实验"
            @change="onExperimentChange"
            style="width: 400px"
          >
            <el-option
              v-for="exp in experiments"
              :key="exp"
              :label="exp"
              :value="exp"
            />
          </el-select>
        </el-form-item>
      </el-form>

      <div v-if="loading" class="loading-box">
        <el-icon class="is-loading"><Loading /></el-icon>
        <span>正在加载数据...</span>
      </div>

      <template v-else-if="rawData.length > 0">
        <el-divider />

        <div class="filters-row">
          <!-- GPU -->
          <div class="filter-group">
            <div class="group-title">GPU</div>
            <el-select v-model="filters.gpu_memory_utilization" multiple clearable placeholder="gpu_memory_utilization">
              <el-option v-for="v in uniqueValues.gpu_memory_utilization" :key="v" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.tensor_parallel_size" multiple clearable placeholder="tensor_parallel_size">
              <el-option v-for="v in uniqueValues.tensor_parallel_size" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>

          <!-- Dataset -->
          <div class="filter-group">
            <div class="group-title">Dataset</div>
            <el-select v-model="filters.dataset_name" multiple clearable placeholder="dataset_name">
              <el-option v-for="v in uniqueValues.dataset_name" :key="v" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.random_input_len" multiple clearable placeholder="random_input_len">
              <el-option v-for="v in uniqueValues.random_input_len" :key="v" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.random_output_len" multiple clearable placeholder="random_output_len">
              <el-option v-for="v in uniqueValues.random_output_len" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>

          <!-- Concurrency -->
          <div class="filter-group">
            <div class="group-title">并发</div>
            <el-select v-model="filters.max_concurrency" multiple clearable placeholder="max_concurrency">
              <el-option v-for="v in uniqueValues.max_concurrency" :key="v" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.request_rate" multiple clearable placeholder="request_rate">
              <el-option v-for="v in uniqueValues.request_rate" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>

          <!-- Quantization -->
          <div class="filter-group">
            <div class="group-title">量化</div>
            <el-select v-model="filters.quantization" multiple clearable placeholder="quantization">
              <el-option v-for="v in uniqueValues.quantization" :key="String(v)" :label="v === NULL_PLACEHOLDER ? 'None' : String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.kv_cache_dtype" multiple clearable placeholder="kv_cache_dtype">
              <el-option v-for="v in uniqueValues.kv_cache_dtype" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>

          <!-- Server -->
          <div class="filter-group">
            <div class="group-title">Serve</div>
            <el-select v-model="filters.enable_prefix_caching" multiple clearable placeholder="enable_prefix_caching">
              <el-option v-for="v in uniqueValues.enable_prefix_caching" :key="String(v)" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.enable_chunked_prefill" multiple clearable placeholder="enable_chunked_prefill">
              <el-option v-for="v in uniqueValues.enable_chunked_prefill" :key="String(v)" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.enforce_eager" multiple clearable placeholder="enforce_eager">
              <el-option v-for="v in uniqueValues.enforce_eager" :key="String(v)" :label="String(v)" :value="v" />
            </el-select>
            <el-select v-model="filters.max_num_seqs" multiple clearable placeholder="max_num_seqs">
              <el-option v-for="v in uniqueValues.max_num_seqs" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>

          <!-- Benchmark -->
          <div class="filter-group">
            <div class="group-title">Benchmark</div>
            <el-select v-model="filters._benchmark_name" multiple clearable placeholder="_benchmark_name">
              <el-option v-for="v in uniqueValues._benchmark_name" :key="v" :label="String(v)" :value="v" />
            </el-select>
          </div>
        </div>

        <el-divider />

        <div v-if="viewMode === 'line'" class="line-controls">
          <div class="selector-label">折线图配置</div>
          <div class="line-controls-row">
            <div class="line-control-item">
              <span class="line-control-label">X 轴参数</span>
              <el-select v-model="xAxisKey" style="width: 200px">
                <el-option v-for="k in xAxisCandidates" :key="k" :label="k" :value="k" />
              </el-select>
            </div>
            <div class="line-control-item">
              <span class="line-control-label">分组维度</span>
              <el-select v-model="groupByKey" style="width: 200px">
                <el-option v-for="k in filterKeys" :key="k" :label="k" :value="k" />
              </el-select>
            </div>
          </div>
        </div>

        <div class="metrics-selector">
          <div class="selector-label">选择要对比的指标</div>
          <el-select v-model="selectedMetrics" multiple clearable style="width: 100%" placeholder="请选择指标">
            <el-option
              v-for="m in availableMetrics"
              :key="m.key"
              :label="m.label"
              :value="m.key"
            />
          </el-select>
        </div>
      </template>
    </el-card>

    <el-card v-if="filteredData.length > 0" class="result-card" shadow="never">
      <template #header>
        <div class="result-header">
          <span>共匹配到 {{ filteredData.length }} 条记录</span>
          <el-radio-group v-model="viewMode" size="small">
            <el-radio-button value="line">折线图</el-radio-button>
            <el-radio-button value="bar">柱形图</el-radio-button>
            <el-radio-button value="table">表格</el-radio-button>
          </el-radio-group>
        </div>
      </template>

      <TrendCharts
        v-if="viewMode === 'line' && selectedMetrics.length > 0"
        :data="filteredData"
        :selected-metrics="selectedMetrics"
        :x-axis-key="xAxisKey"
        :group-by-key="groupByKey"
      />

      <MetricCharts
        v-else-if="viewMode === 'bar' && selectedMetrics.length > 0"
        :data="filteredData"
        :selected-metrics="selectedMetrics"
      />

      <div v-else-if="viewMode !== 'table' && selectedMetrics.length === 0" class="empty-tip">
        <el-empty description="请先选择要对比的指标" />
      </div>

      <el-table
        v-if="viewMode === 'table'"
        :data="filteredData"
        height="600"
        border
        stripe
      >
        <el-table-column prop="_subdirName" label="目录名" width="300" show-overflow-tooltip />
        <el-table-column prop="_benchmark_name" label="benchmark" width="160" />
        <el-table-column
          v-for="m in selectedMetrics"
          :key="m"
          :prop="m"
          :label="m"
          width="140"
          sortable
        />
      </el-table>
    </el-card>

    <el-card v-else-if="!loading && rawData.length > 0" class="result-card" shadow="never">
      <el-empty description="没有匹配到数据，请调整过滤条件" />
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Loading } from '@element-plus/icons-vue'
import { getExperiments, getSubdirs, getJsonFile } from '../api.js'
import MetricCharts from '../components/MetricCharts.vue'
import TrendCharts from '../components/TrendCharts.vue'

const route = useRoute()
const router = useRouter()

const experiments = ref([])
const selectedExperiment = ref('')
const loading = ref(false)
const rawData = ref([])
const viewMode = ref('bar')
const xAxisKey = ref('max_concurrency')
const groupByKey = ref('quantization')
const initialized = ref(false)

const xAxisCandidates = [
  'max_concurrency', 'random_input_len', 'random_output_len',
  'max_num_seqs', 'request_rate',
]

const availableMetrics = [
  { key: 'request_throughput', label: 'request_throughput' },
  { key: 'output_throughput', label: 'output_throughput' },
  { key: 'total_token_throughput', label: 'total_token_throughput' },
  { key: 'mean_ttft_ms', label: 'mean_ttft_ms' },
  { key: 'median_ttft_ms', label: 'median_ttft_ms' },
  { key: 'p99_ttft_ms', label: 'p99_ttft_ms' },
  { key: 'mean_tpot_ms', label: 'mean_tpot_ms' },
  { key: 'median_tpot_ms', label: 'median_tpot_ms' },
  { key: 'p99_tpot_ms', label: 'p99_tpot_ms' },
  { key: 'mean_itl_ms', label: 'mean_itl_ms' },
  { key: 'median_itl_ms', label: 'median_itl_ms' },
  { key: 'p99_itl_ms', label: 'p99_itl_ms' },
  { key: 'mean_e2el_ms', label: 'mean_e2el_ms' },
  { key: 'median_e2el_ms', label: 'median_e2el_ms' },
  { key: 'p99_e2el_ms', label: 'p99_e2el_ms' },
  { key: 'duration', label: 'duration' },
  { key: 'completed', label: 'completed' },
  { key: 'failed', label: 'failed' },
]

const selectedMetrics = ref(['request_throughput', 'mean_ttft_ms', 'output_throughput'])

const filterKeys = [
  'gpu_memory_utilization',
  'tensor_parallel_size',
  'dataset_name',
  'random_input_len',
  'random_output_len',
  'max_concurrency',
  'request_rate',
  'quantization',
  'kv_cache_dtype',
  'enable_prefix_caching',
  'enable_chunked_prefill',
  'enforce_eager',
  'max_num_seqs',
  '_benchmark_name',
]

const filters = ref({})
filterKeys.forEach(k => {
  filters.value[k] = []
})

const NULL_PLACEHOLDER = '__null__'

const uniqueValues = computed(() => {
  const result = {}
  filterKeys.forEach(k => {
    const vals = new Set()
    rawData.value.forEach(d => {
      if (d[k] !== undefined) {
        vals.add(d[k] === null ? NULL_PLACEHOLDER : d[k])
      }
    })
    result[k] = Array.from(vals).sort((a, b) => {
      if (a === NULL_PLACEHOLDER) return -1
      if (b === NULL_PLACEHOLDER) return 1
      if (typeof a === 'number' && typeof b === 'number') return a - b
      return String(a).localeCompare(String(b))
    })
  })
  return result
})

const filteredData = computed(() => {
  return rawData.value.filter(d => {
    for (const key of filterKeys) {
      const selected = filters.value[key]
      if (selected && selected.length > 0) {
        const val = d[key] === null ? NULL_PLACEHOLDER : d[key]
        if (!selected.includes(val)) {
          return false
        }
      }
    }
    return true
  })
})

// ── URL 状态序列化 / 反序列化 ──────────────────────────────────────

function stateToQuery() {
  const q = {}
  if (selectedExperiment.value) q.exp = selectedExperiment.value
  if (viewMode.value !== 'bar') q.view = viewMode.value
  if (selectedMetrics.value.length) q.metrics = selectedMetrics.value.join(',')
  if (xAxisKey.value !== 'max_concurrency') q.xAxis = xAxisKey.value
  if (groupByKey.value !== 'quantization') q.groupBy = groupByKey.value
  filterKeys.forEach(k => {
    const v = filters.value[k]
    if (v && v.length) {
      q[k] = v.map(x => x === NULL_PLACEHOLDER ? 'null' : String(x)).join(',')
    }
  })
  return q
}

function parseFilterValue(raw) {
  if (raw === 'null') return NULL_PLACEHOLDER
  if (raw === 'true') return true
  if (raw === 'false') return false
  const n = Number(raw)
  if (!isNaN(n) && raw !== '') return n
  return raw
}

function restoreFiltersFromQuery() {
  const q = route.query
  filterKeys.forEach(k => {
    if (q[k]) {
      filters.value[k] = String(q[k]).split(',').map(parseFilterValue)
    }
  })
}

// 监听所有状态变化，同步写入 URL
watch(
  [selectedExperiment, viewMode, selectedMetrics, filters, xAxisKey, groupByKey],
  () => {
    if (!initialized.value) return
    router.replace({ query: stateToQuery() })
  },
  { deep: true }
)

// ────────────────────────────────────────────────────────────────────

async function fetchExperiments() {
  try {
    const data = await getExperiments()
    experiments.value = data.experiments || []
    const urlExp = route.query.exp
    if (urlExp && experiments.value.includes(urlExp)) {
      selectedExperiment.value = urlExp
    } else if (experiments.value.length > 0) {
      selectedExperiment.value = experiments.value[0]
    }
    if (selectedExperiment.value) {
      await loadExperimentData()
      restoreFiltersFromQuery()
    }
  } catch (e) {
    console.error(e)
  }
}

async function onExperimentChange() {
  if (!selectedExperiment.value) return
  filterKeys.forEach(k => { filters.value[k] = [] })
  await loadExperimentData()
}

async function loadExperimentData() {
  loading.value = true
  rawData.value = []
  try {
    const { subdirs } = await getSubdirs(selectedExperiment.value)
    // Load all summary.json in parallel
    const promises = subdirs.map(async (subdir) => {
      if (!subdir.files.includes('summary.json')) return null
      try {
        const raw = await getJsonFile(selectedExperiment.value, subdir.name, 'summary.json')
        const obj = Array.isArray(raw) ? raw[0] : raw
        return {
          ...obj,
          _subdirName: subdir.name,
          _xLabel: obj._benchmark_name || subdir.name,
        }
      } catch (e) {
        console.error('Failed to load', subdir.name, e)
        return null
      }
    })
    const results = await Promise.all(promises)
    rawData.value = results.filter(r => r !== null)
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const q = route.query
  if (q.view) viewMode.value = q.view
  if (q.metrics) selectedMetrics.value = q.metrics.split(',')
  if (q.xAxis) xAxisKey.value = q.xAxis
  if (q.groupBy) groupByKey.value = q.groupBy
  await fetchExperiments()
  initialized.value = true
})
</script>

<style scoped>
.compare-view {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.control-card {
  border-radius: 8px;
}
.loading-box {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 20px 0;
  color: #909399;
}
.filters-row {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.filter-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.group-title {
  font-weight: 600;
  font-size: 13px;
  color: #606266;
}
.line-controls {
  margin-bottom: 12px;
}
.line-controls-row {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.line-control-item {
  display: flex;
  align-items: center;
  gap: 8px;
}
.line-control-label {
  font-size: 13px;
  color: #606266;
  white-space: nowrap;
}
.metrics-selector {
  margin-top: 8px;
}
.selector-label {
  font-weight: 600;
  margin-bottom: 8px;
  color: #303133;
}
.result-card {
  border-radius: 8px;
}
.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
}
.empty-tip {
  padding: 40px 0;
}
</style>
