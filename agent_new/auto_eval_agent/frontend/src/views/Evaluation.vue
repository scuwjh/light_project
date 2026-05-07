<template>
  <div class="evaluation-page">
    <el-row :gutter="24">
      <!-- 左侧：文件管理和规则选择 -->
      <el-col :span="12">
        <!-- 文件管理 -->
        <el-card class="section-card">
          <template #header>
            <div class="card-header">
              <span>订单消息文件</span>
              <el-button type="primary" link @click="showUploadDialog = true">
                <el-icon><Upload /></el-icon>
                上传文件
              </el-button>
            </div>
          </template>

          <el-table
            :data="fileList"
            style="width: 100%"
            @row-click="selectFile"
            :row-class-name="getRowClassName"
            highlight-current-row
          >
            <el-table-column prop="filename" label="文件名" />
            <el-table-column prop="uploaded_at" label="上传时间" width="180">
              <template #default="{ row }">
                {{ formatTime(row.uploaded_at) }}
              </template>
            </el-table-column>
            <el-table-column label="选择" width="80">
              <template #default="{ row }">
                <el-icon v-if="selectedFile?.id === row.id" color="#667eea">
                  <Check />
                </el-icon>
              </template>
            </el-table-column>
          </el-table>
        </el-card>

        <!-- 规则选择 -->
        <el-card class="section-card">
          <template #header>
            <div class="card-header">
              <span>评估配置</span>
            </div>
          </template>

          <el-form label-width="100px">
            <el-form-item label="选择规则">
              <div style="display: flex; gap: 8px; align-items: center;">
                <el-select
                  v-model="selectedRules"
                  placeholder="请选择评估规则（可多选）"
                  style="flex: 1"
                  multiple
                  collapse-tags
                  collapse-tags-tooltip
                >
                  <el-option
                    v-for="rule in rules"
                    :key="rule.id"
                    :label="rule.name"
                    :value="rule.id"
                  />
                </el-select>
                <el-button
                  type="primary"
                  plain
                  size="default"
                  @click="selectAllRules"
                  :disabled="selectedRules.length === rules.length"
                >
                  全选
                </el-button>
                <el-button
                  size="default"
                  @click="clearAllRules"
                  :disabled="selectedRules.length === 0"
                >
                  清空
                </el-button>
              </div>
            </el-form-item>

            <el-form-item label="评估轮次">
              <el-input-number
                v-model="evaluationCount"
                :min="1"
                :max="10"
                :step="1"
              />
              <span class="help-text">（1-10次）</span>
            </el-form-item>

            <el-form-item label="评估说明">
              <div class="eval-description">
                <p v-if="selectedRules.length > 0 && selectedFile">
                  <el-icon><Document /></el-icon>
                  <span v-if="selectedRules.length === 1">
                    单个子项评估：用「{{ getRuleName(selectedRules[0]) }}」评估「{{ selectedFile.filename }}」，评估{{ evaluationCount }}次
                  </span>
                  <span v-else>
                    多个子项评估：用「{{ selectedRules.map(id => getRuleName(id)).join(' + ') }}」评估「{{ selectedFile.filename }}」，评估{{ evaluationCount }}次
                  </span>
                </p>
                <p v-else class="placeholder">
                  请选择文件和规则
                </p>
              </div>
            </el-form-item>

            <el-form-item>
              <el-button
                type="primary"
                size="large"
                @click="startEvaluation"
                :disabled="!canStartEvaluation"
                :loading="isEvaluating"
              >
                <el-icon><VideoPlay /></el-icon>
                默认评估
              </el-button>
              <el-button size="large" disabled>
                自定义评估
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <!-- 右侧：评估结果列表 -->
      <el-col :span="12">
        <el-card class="section-card">
          <template #header>
            <div class="card-header">
              <span>评估结果列表</span>
              <el-button type="primary" link @click="loadReports" :loading="isLoadingReports">
                <el-icon><Refresh /></el-icon>
                刷新
              </el-button>
            </div>
          </template>

          <!-- 分组筛选区域 -->
          <div class="report-filter">
            <el-select v-model="groupBy" placeholder="分组方式" style="width: 140px">
              <el-option label="按规则分组" value="rule" />
              <el-option label="按文件分组" value="file" />
            </el-select>

            <el-select
              v-model="selectedReport"
              placeholder="选择报告"
              clearable
              style="flex: 1; max-width: 320px"
            >
              <el-option-group
                v-for="group in reportOptions"
                :key="group.label"
                :label="group.label"
              >
                <el-option
                  v-for="option in group.options"
                  :key="option.value"
                  :label="option.label"
                  :value="option.value"
                />
              </el-option-group>
            </el-select>
          </div>

          <el-table
            :data="filteredReports"
            style="width: 100%"
            v-loading="isLoadingReports"
          >
            <el-table-column prop="file" label="文件名" min-width="150">
              <template #default="{ row }">
                {{ row.file }}.txt
              </template>
            </el-table-column>
            <el-table-column prop="rule" label="规则" width="100">
              <template #default="{ row }">
                <el-tag size="small">{{ row.rule }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="count" label="轮次" width="70" align="center">
              <template #default="{ row }">
                {{ row.count }}次
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="90" align="center">
              <template #default="{ row }">
                <el-tag :type="row.status === 'completed' ? 'success' : 'warning'" size="small">
                  {{ row.status === 'completed' ? '已完成' : '未完成' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="120" align="center">
              <template #default="{ row }">
                <el-button
                  type="primary"
                  link
                  size="small"
                  @click="downloadReportByFilename(row.filename)"
                >
                  <el-icon><Download /></el-icon>
                  下载
                </el-button>
                <el-button
                  type="danger"
                  link
                  size="small"
                  @click="handleDeleteReport(row)"
                >
                  <el-icon><Delete /></el-icon>
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>

          <el-empty v-if="filteredReports.length === 0 && !isLoadingReports" description="暂无评估结果" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 上传对话框 -->
    <el-dialog
      v-model="showUploadDialog"
      title="上传订单文件"
      width="400px"
    >
      <el-upload
        drag
        action="/api/files/upload"
        :auto-upload="true"
        :on-success="handleUploadSuccess"
        :on-error="handleUploadError"
        accept=".txt,.json"
        name="file"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">
          拖拽文件到此处，或 <em>点击上传</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">
            支持 .txt 和 .json 格式的文件
          </div>
        </template>
      </el-upload>
    </el-dialog>

    <!-- 评估完成提示 -->
    <el-dialog
      v-model="showResultDialog"
      title="评估已发起"
      width="400px"
    >
      <div class="result-dialog-content">
        <el-icon color="#67C23A" :size="48"><SuccessFilled /></el-icon>
        <p>评估过程需要几分钟，请稍后刷新评估结果列表查看</p>
        <p class="task-id">文件名: {{ selectedFile?.filename }}</p>
        <p class="task-id">规则: {{ selectedRules.map(id => getRuleName(id)).join(' + ') }}</p>
        <p class="task-id">轮次: {{ evaluationCount }}次</p>
      </div>
      <template #footer>
        <el-button type="primary" @click="showResultDialog = false">
          确定
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import {
  Upload, UploadFilled, Check, Document,
  VideoPlay, Refresh, Download, Delete, SuccessFilled
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { filesAPI, rulesAPI, evaluationAPI } from '../api'

// State
const fileList = ref([])
const rules = ref([])
const reportList = ref([])
const selectedFile = ref(null)
const selectedRules = ref([])  // Changed from selectedRule to selectedRules (array)
const evaluationCount = ref(3)
const showUploadDialog = ref(false)
const showResultDialog = ref(false)
const isEvaluating = ref(false)
const isLoadingReports = ref(false)

// 分组筛选相关 state
const groupBy = ref('rule')  // 'rule' | 'file'
const selectedReport = ref(null)

// Computed
const getRuleName = (ruleId) => {
  const rule = rules.value.find(r => r.id === ruleId)
  return rule?.name || ruleId || ''
}

const canStartEvaluation = computed(() => {
  return selectedFile.value && selectedRules.value.length > 0 && !isEvaluating.value
})

// 分组筛选 Computed
// 按规则分组的报告
const reportsByRule = computed(() => {
  const groups = {}
  reportList.value.forEach(report => {
    if (!groups[report.rule]) groups[report.rule] = []
    groups[report.rule].push(report)
  })
  return groups
})

// 按文件分组的报告
const reportsByFile = computed(() => {
  const groups = {}
  reportList.value.forEach(report => {
    if (!groups[report.file]) groups[report.file] = []
    groups[report.file].push(report)
  })
  return groups
})

// 报告下拉选项（带分组）
const reportOptions = computed(() => {
  const source = groupBy.value === 'rule' ? reportsByRule.value : reportsByFile.value
  return Object.entries(source).map(([key, reports]) => ({
    label: key,
    options: reports.map(r => ({
      label: `${r.file} + ${r.rule} (${r.count}次)`,
      value: r.filename
    }))
  }))
})

// 筛选后的报告列表
const filteredReports = computed(() => {
  if (!selectedReport.value) return reportList.value
  return reportList.value.filter(r => r.filename === selectedReport.value)
})

// Methods
const loadFiles = async () => {
  try {
    fileList.value = await filesAPI.list()
  } catch (error) {
    ElMessage.error('加载文件列表失败')
  }
}

const loadRules = async () => {
  try {
    rules.value = await rulesAPI.list()
  } catch (error) {
    ElMessage.error('加载规则列表失败')
  }
}

const loadReports = async () => {
  try {
    isLoadingReports.value = true
    const response = await evaluationAPI.listReports()
    reportList.value = response.reports || []
  } catch (error) {
    ElMessage.error('加载评估结果列表失败')
  } finally {
    isLoadingReports.value = false
  }
}

const selectFile = (row) => {
  selectedFile.value = row
}

const getRowClassName = ({ row }) => {
  return selectedFile.value?.id === row.id ? 'selected-row' : ''
}

const formatTime = (timeStr) => {
  if (!timeStr) return '-'
  return new Date(timeStr).toLocaleString('zh-CN')
}

const startEvaluation = async () => {
  if (!canStartEvaluation.value) return

  try {
    isEvaluating.value = true
    await evaluationAPI.start({
      file_id: selectedFile.value.id,
      rule_ids: selectedRules.value,  // Changed from rule_id to rule_ids (array)
      evaluation_count: evaluationCount.value,
    })

    showResultDialog.value = true

    // Refresh report list after starting evaluation
    loadReports()
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '发起评估失败')
  } finally {
    isEvaluating.value = false
  }
}

const selectAllRules = () => {
  selectedRules.value = rules.value.map(r => r.id)
}

const clearAllRules = () => {
  selectedRules.value = []
}

const downloadReportByFilename = async (filename) => {
  try {
    // Create a temporary task-like structure to use the existing download function
    const response = await evaluationAPI.downloadReportDirect(filename)
    const blob = new Blob([response.data], { type: 'text/markdown' })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)
    ElMessage.success('下载成功')
  } catch (error) {
    ElMessage.error('下载失败')
  }
}

const handleDeleteReport = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除评估结果 "${row.file}.txt + ${row.rule} + ${row.count}次" 吗？此操作不可恢复。`,
      '确认删除',
      {
        confirmButtonText: '确定删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )

    await evaluationAPI.deleteReport(row.filename)
    ElMessage.success('删除成功')
    loadReports()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error(error.response?.data?.detail || '删除失败')
    }
  }
}

const handleUploadSuccess = (response) => {
  if (response.success) {
    ElMessage.success('文件上传成功')
    showUploadDialog.value = false
    loadFiles()
  } else {
    ElMessage.error(response.message || '上传失败')
  }
}

const handleUploadError = () => {
  ElMessage.error('上传失败')
}

// Add the direct download method to evaluationAPI
import client from '../api/client'
evaluationAPI.downloadReportDirect = (filename) => {
  return client.get(`/evaluation/reports/${filename}/download`, {
    responseType: 'blob',
  })
}

// Lifecycle
onMounted(() => {
  loadFiles()
  loadRules()
  loadReports()
})
</script>

<style scoped>
.evaluation-page {
  max-width: 1400px;
  margin: 0 auto;
}

.section-card {
  margin-bottom: 24px;
  height: fit-content;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.eval-description {
  background: #f5f7fa;
  padding: 16px;
  border-radius: 8px;
  min-height: 60px;
}

.eval-description p {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #606266;
  margin: 0;
}

.eval-description .placeholder {
  color: #909399;
}

.help-text {
  margin-left: 8px;
  color: #909399;
  font-size: 13px;
}

.result-dialog-content {
  text-align: center;
  padding: 24px;
}

.result-dialog-content p {
  margin: 16px 0;
  font-size: 16px;
}

.result-dialog-content .task-id {
  font-size: 12px;
  color: #909399;
}

.report-filter {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.report-filter .el-select {
  flex-shrink: 0;
}

:deep(.selected-row) {
  background-color: #ecf5ff !important;
  cursor: pointer;
}

:deep(.el-table__row) {
  cursor: pointer;
}
</style>
