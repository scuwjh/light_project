<template>
  <el-dialog
    v-model="dialogVisible"
    title="Response 预览"
    width="95%"
    height="85vh"
    :before-close="handleClose"
  >
    <div v-loading="loading">
      <el-alert
        v-if="responses.length === 0"
        type="info"
        :closable="false"
        show-icon
      >
        该 context 暂无 response
      </el-alert>

      <el-table
        v-else
        :data="responses"
        stripe
        style="width: 100%"
        max-height="calc(85vh - 150px)"
      >
        <el-table-column type="index" label="#" width="60" />

        <el-table-column prop="content" label="Content" min-width="250">
          <template #default="{ row }">
            <div class="content-preview">{{ row.content }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="model" label="Model" width="120" />

        <el-table-column prop="model_version" label="Model Version" width="120" />

        <el-table-column label="Judger" width="250">
          <template #default="{ row }">
            <div class="judger-selection">
              <el-select
                v-model="row.selectedJudgers"
                multiple
                placeholder="选择 judgers"
                size="small"
                style="width: 100%; margin-bottom: 4px"
                collapse-tags
                collapse-tags-tooltip
              >
                <el-option
                  v-for="judger in judgerOptions"
                  :key="judger.value"
                  :label="judger.label"
                  :value="judger.value"
                />
              </el-select>
              <div v-if="row.selectedJudgers && row.selectedJudgers.length > 0" class="selected-tags">
                <div
                  v-for="judgerId in row.selectedJudgers"
                  :key="judgerId"
                  class="judger-tag-wrapper"
                >
                  <el-tag
                    size="small"
                    closable
                    @close="removeJudgerFromRow(row, judgerId)"
                  >
                    {{ getJudgerLabel(judgerId) }}
                  </el-tag>
                  <el-button
                    size="small"
                    text
                    type="primary"
                    @click="openJudgerConfig(row, judgerId)"
                    style="padding: 0 4px; margin-left: 4px"
                  >
                    <el-icon><Setting /></el-icon>
                  </el-button>
                </div>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="Actions" width="180" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              type="primary"
              size="small"
              :disabled="!row.selectedJudgers || row.selectedJudgers.length === 0"
              :loading="row.judging"
              @click="handleJudge(row)"
            >
              Judge
            </el-button>
            <el-button
              size="small"
              @click="openHumanAnnotation(row)"
            >
              Human Note
            </el-button>
          </template>
        </el-table-column>

        <el-table-column type="expand" width="50">
          <template #default="{ row }">
            <div class="expanded-content">
              <!-- Judgment Results Section -->
              <div v-if="row.judgeResults && row.judgeResults.length > 0" class="judge-results">
                <h4>Judgment Results:</h4>
                <div
                  v-for="(result, index) in row.judgeResults"
                  :key="index"
                  class="result-item"
                >
                  <el-card shadow="hover">
                    <template #header>
                      <div class="result-header">
                        <span class="judger-name">{{ result.judger }}</span>
                        <el-tag
                          :type="getScoreTagType(result.score)"
                          size="small"
                        >
                          Score: {{ result.score }}
                        </el-tag>
                      </div>
                    </template>

                    <!-- Judgment Details -->
                    <div class="judgment-details">
                      <div class="detail-row">
                        <strong>Model:</strong>
                        <span>{{ result.config?.model || 'N/A' }}</span>
                      </div>
                      <div class="detail-row">
                        <strong>Temperature:</strong>
                        <span>{{ result.config?.temperature ?? 'N/A' }}</span>
                      </div>
                      <div v-if="result.config?.prompt_content" class="detail-row">
                        <strong>Custom Prompt:</strong>
                        <el-text type="info" size="small" truncated>{{ result.config.prompt_content }}</el-text>
                      </div>
                    </div>

                    <!-- Reasoning -->
                    <div class="reasoning">
                      <strong>Reasoning:</strong>
                      <p>{{ result.reasoning }}</p>
                    </div>

                    <!-- Human Review Section -->
                    <el-divider />
                    <div class="human-review">
                      <div class="review-header">
                        <strong>Your Review:</strong>
                      </div>
                      <div class="review-content">
                        <el-rate
                          v-model="result.human_review.user_grade"
                          :max="5"
                          show-score
                          text-color="#ff9900"
                          @change="handleHumanReviewChange(result)"
                        />
                        <el-input
                          v-model="result.human_review.user_note"
                          type="textarea"
                          :rows="2"
                          placeholder="Add your notes about this judgment..."
                          @blur="handleHumanReviewChange(result)"
                          style="margin-top: 8px"
                        />
                      </div>
                    </div>
                  </el-card>
                </div>
              </div>
              <div v-else class="no-judgment-results">
                <el-empty description="No judgment results yet" :image-size="60" />
              </div>

              <!-- Human Annotations Section -->
              <el-divider />
              <div v-if="row.humanAnnotations && row.humanAnnotations.length > 0" class="human-annotations">
                <h4>Human Annotations:</h4>
                <div
                  v-for="(annotation, index) in row.humanAnnotations"
                  :key="'annotation-' + index"
                  class="annotation-item"
                >
                  <el-card shadow="hover">
                    <template #header>
                      <div class="annotation-header">
                        <span class="annotator-name">{{ annotation.annotator || 'Anonymous' }}</span>
                        <el-tag
                          :type="getScoreTagType(annotation.grade)"
                          size="small"
                        >
                          Grade: {{ annotation.grade }}
                        </el-tag>
                      </div>
                    </template>

                    <!-- Annotation Reasoning -->
                    <div class="annotation-reasoning">
                      <strong>Reasoning:</strong>
                      <p>{{ annotation.reasoning || 'No reasoning provided' }}</p>
                    </div>
                  </el-card>
                </div>
              </div>
              <div v-else class="no-human-annotations">
                <el-empty description="No human annotations yet" :image-size="60" />
              </div>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <template #footer>
      <el-button @click="handleClose">关闭</el-button>
    </template>

    <!-- Judger Configuration Dialog -->
    <JudgerConfigDialog
      v-model="showConfigDialog"
      :judger-id="currentConfigJudgerId"
      :judger-name="getJudgerLabel(currentConfigJudgerId)"
      :config="getCurrentJudgerConfig()"
      @save="handleSaveJudgerConfig"
    />

    <!-- Human Annotation Dialog -->
    <el-dialog
      v-model="showHumanAnnotationDialog"
      title="Human Annotation"
      width="600px"
    >
      <el-form label-width="120px">
        <el-form-item label="Annotator">
          <el-input v-model="currentAnnotation.annotator" placeholder="Enter your name" />
        </el-form-item>
        <el-form-item label="Grade">
          <el-select v-model="currentAnnotation.grade" placeholder="Select grade">
            <el-option label="P (Positive)" value="P" />
            <el-option label="N (Negative)" value="N" />
            <el-option label="M (Neutral)" value="M" />
          </el-select>
        </el-form-item>
        <el-form-item label="Reasoning">
          <el-input
            v-model="currentAnnotation.reasoning"
            type="textarea"
            :rows="6"
            placeholder="Explain your annotation..."
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showHumanAnnotationDialog = false">Cancel</el-button>
        <el-button type="primary" @click="saveHumanAnnotation">Save</el-button>
      </template>
    </el-dialog>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Setting } from '@element-plus/icons-vue'
import { getResponsesByContext, judgeResponse } from '@/api/annotation'
import { getConfigOptions } from '@/api/config'
import JudgerConfigDialog from './JudgerConfigDialog.vue'

const props = defineProps({
  modelValue: Boolean,
  ctxId: String,
  taskJudgerIds: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['update:modelValue'])

const dialogVisible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

const loading = ref(false)
const responses = ref([])
const judgerOptions = ref([])

// Judger configuration states
const showConfigDialog = ref(false)
const currentConfigJudgerId = ref('')
const currentConfigRowRespId = ref('')
const judgerConfigs = ref({}) // Store configs for each judger per row: { resp_id: { judger_id: { temperature, promptTemplate, promptContent } } }

// Human annotation states
const showHumanAnnotationDialog = ref(false)
const currentAnnotationRespId = ref('')
const currentAnnotation = ref({
  annotator: '',
  grade: '',
  reasoning: ''
})

const loadResponses = async () => {
  if (!props.ctxId) return

  loading.value = true
  try {
    const result = await getResponsesByContext(props.ctxId)
    responses.value = (result.responses || []).map(r => ({
      ...r,
      selectedJudgers: [],
      judging: false,
      // Load existing evaluations from backend
      judgeResults: (r.evaluations || []).map(e => ({
        judger: e.judger_name || e.judger_id,
        score: e.grade,
        reasoning: e.reasoning,
        config: {
          model: e.model,
          temperature: e.temperature,
          prompt_content: e.prompt_content
        },
        eval_id: e.eval_id,
        human_review: e.human_review || {}
      })),
      // Load human annotations from backend
      humanAnnotations: (r.human_annotations || []).map(a => ({
        annotator: a.annotator,
        grade: a.grade,
        reasoning: a.reasoning
      }))
    }))
  } catch (error) {
    ElMessage.error('加载 responses 失败: ' + (error.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

const loadJudgerOptions = async () => {
  try {
    const result = await getConfigOptions('judger')
    const allJudgers = result.options || []

    console.log('[ResponsePreviewDialog] loadJudgerOptions called')
    console.log('[ResponsePreviewDialog] taskJudgerIds:', props.taskJudgerIds)
    console.log('[ResponsePreviewDialog] allJudgers count:', allJudgers.length)

    // Filter judgers based on task's judger_ids
    if (props.taskJudgerIds && props.taskJudgerIds.length > 0) {
      judgerOptions.value = allJudgers.filter(j => props.taskJudgerIds.includes(j.value))
      console.log('[ResponsePreviewDialog] Filtered judgers count:', judgerOptions.value.length)
    } else {
      judgerOptions.value = allJudgers
      console.log('[ResponsePreviewDialog] No filter applied, using all judgers')
    }
  } catch (error) {
    console.error('加载 judger 选项失败:', error)
  }
}

// Judger configuration management
const openJudgerConfig = (row, judgerId) => {
  currentConfigRowRespId.value = row.resp_id
  currentConfigJudgerId.value = judgerId
  showConfigDialog.value = true
}

const getCurrentJudgerConfig = () => {
  const rowConfigs = judgerConfigs.value[currentConfigRowRespId.value] || {}
  return rowConfigs[currentConfigJudgerId.value] || {
    temperature: 0.7,
    promptTemplate: 'default'
  }
}

const handleSaveJudgerConfig = ({ judgerId, config }) => {
  const respId = currentConfigRowRespId.value

  if (!judgerConfigs.value[respId]) {
    judgerConfigs.value[respId] = {}
  }

  judgerConfigs.value[respId][judgerId] = config

  console.log('[ResponsePreviewDialog] Saved config for', judgerId, ':', config)
}

// Judge functionality
const handleJudge = async (row) => {
  if (!row.selectedJudgers || row.selectedJudgers.length === 0) {
    ElMessage.warning('请先选择至少一个 judger')
    return
  }

  // Build judger configurations
  const rowConfigs = judgerConfigs.value[row.resp_id] || {}
  const judgerConfigurations = row.selectedJudgers.map(judgerId => {
    const config = rowConfigs[judgerId] || {
      temperature: 0.7,
      promptTemplate: 'default',
      promptContent: ''
    }
    return {
      judger_id: judgerId,
      temperature: config.temperature,
      prompt_template_id: config.promptTemplate,
      prompt_content: config.promptContent
    }
  })

  row.judging = true
  try {
    const result = await judgeResponse({
      resp_id: row.resp_id,
      ctx_id: props.ctxId,
      judger_configs: judgerConfigurations
    })

    // Store judge results
    row.judgeResults = result.results || []

    ElMessage.success(`成功使用 ${row.selectedJudgers.length} 个 judger 进行评判`)
  } catch (error) {
    ElMessage.error('评判失败: ' + (error.message || '未知错误'))
  } finally {
    row.judging = false
  }
}

const handleClose = () => {
  dialogVisible.value = false
}

// Get judger label by ID
const getJudgerLabel = (judgerId) => {
  const judger = judgerOptions.value.find(j => j.value === judgerId)
  return judger?.label || judgerId
}

// Remove judger from row
const removeJudgerFromRow = (row, judgerId) => {
  row.selectedJudgers = row.selectedJudgers.filter(id => id !== judgerId)
}

// Get tag type based on score
const getScoreTagType = (score) => {
  const scoreStr = String(score).toLowerCase()

  // Map common score values to tag types
  if (scoreStr === 'good' || scoreStr === 'excellent' || scoreStr === 'p') {
    return 'success'
  } else if (scoreStr === 'bad' || scoreStr === 'poor' || scoreStr === 'n') {
    return 'danger'
  } else if (scoreStr === 'neutral' || scoreStr === 'm') {
    return 'warning'
  }

  // Default to info for unknown scores
  return 'info'
}

const handleHumanReviewChange = async (result) => {
  if (!result.eval_id) {
    ElMessage.warning('无法保存：缺少 eval_id')
    return
  }

  try {
    // Dynamically import the API function
    const { updateHumanReview } = await import('@/api/annotation')

    await updateHumanReview(result.eval_id, {
      user_grade: result.human_review.user_grade || null,
      user_note: result.human_review.user_note || null
    })

    ElMessage.success('Review saved successfully')
  } catch (error) {
    ElMessage.error('Failed to save review: ' + (error.message || '未知错误'))
  }
}

// Human annotation functions
const openHumanAnnotation = (row) => {
  currentAnnotationRespId.value = row.resp_id
  currentAnnotation.value = {
    annotator: '',
    grade: '',
    reasoning: ''
  }
  showHumanAnnotationDialog.value = true
}

const saveHumanAnnotation = async () => {
  if (!currentAnnotation.value.annotator || !currentAnnotation.value.grade || !currentAnnotation.value.reasoning) {
    ElMessage.warning('请填写所有必填字段')
    return
  }

  try {
    // Dynamically import the API function
    const { createHumanAnnotation } = await import('@/api/annotation')

    await createHumanAnnotation({
      resp_id: currentAnnotationRespId.value,
      ctx_id: props.ctxId,
      annotator: currentAnnotation.value.annotator,
      grade: currentAnnotation.value.grade,
      reasoning: currentAnnotation.value.reasoning
    })

    ElMessage.success('Human annotation saved successfully')
    showHumanAnnotationDialog.value = false

    // Reload responses to show new annotation
    await loadResponses()
  } catch (error) {
    ElMessage.error('Failed to save annotation: ' + (error.message || '未知错误'))
  }
}

watch(dialogVisible, (newVal) => {
  if (newVal) {
    console.log('[ResponsePreviewDialog] Dialog opened')
    loadResponses()
    loadJudgerOptions()
  }
})

// Reload judger options when taskJudgerIds changes
watch(() => props.taskJudgerIds, (newVal) => {
  console.log('[ResponsePreviewDialog] taskJudgerIds watch triggered, newVal:', newVal)
  if (dialogVisible.value) {
    loadJudgerOptions()
  }
}, { deep: true })
</script>

<style scoped>
.content-preview {
  max-height: 100px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.5;
}

.note-view {
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 13px;
  color: #606266;
  transition: background-color 0.2s;
  min-height: 20px;
  max-height: 60px;
  overflow-y: auto;
}

.note-view:hover {
  background-color: #f5f7fa;
}

.judge-results {
  padding: 20px;
  background-color: #f9f9f9;
}

.judge-results h4 {
  margin-top: 0;
  margin-bottom: 15px;
  color: #303133;
}

.result-item {
  margin-bottom: 15px;
}

.result-item:last-child {
  margin-bottom: 0;
}

.result-header {
  display: flex;
  align-items: center;
  gap: 10px;
}

.judger-name {
  font-weight: 600;
  color: #409eff;
  flex: 1;
}

.reasoning {
  font-size: 14px;
  line-height: 1.6;
}

.reasoning strong {
  color: #606266;
  display: block;
  margin-bottom: 8px;
}

.reasoning p {
  margin: 0;
  color: #303133;
  white-space: pre-wrap;
  word-break: break-word;
}

.no-results {
  padding: 40px 20px;
  text-align: center;
}

.expanded-content {
  padding: 20px;
  background-color: #f9f9f9;
}

.no-judgment-results,
.no-human-annotations {
  padding: 20px;
  text-align: center;
}

.human-annotations {
  margin-top: 20px;
}

.human-annotations h4 {
  margin-top: 0;
  margin-bottom: 15px;
  color: #303133;
}

.annotation-item {
  margin-bottom: 15px;
}

.annotation-item:last-child {
  margin-bottom: 0;
}

.annotation-header {
  display: flex;
  align-items: center;
  gap: 10px;
}

.annotator-name {
  font-weight: 600;
  color: #67c23a;
  flex: 1;
}

.annotation-reasoning {
  font-size: 14px;
  line-height: 1.6;
}

.annotation-reasoning strong {
  color: #606266;
  display: block;
  margin-bottom: 8px;
}

.annotation-reasoning p {
  margin: 0;
  color: #303133;
  white-space: pre-wrap;
  word-break: break-word;
}

:deep(.el-table__expanded-cell) {
  padding: 0 !important;
}

.judger-selection {
  width: 100%;
}

.selected-tags {
  display: flex;
  flex-wrap: wrap;
  margin-top: 4px;
  gap: 4px;
}

.judger-tag-wrapper {
  display: inline-flex;
  align-items: center;
  margin-bottom: 4px;
}

.judgment-details {
  margin-bottom: 16px;
  padding: 12px;
  background-color: #f5f7fa;
  border-radius: 4px;
}

.detail-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.detail-row:last-child {
  margin-bottom: 0;
}

.detail-row strong {
  min-width: 120px;
  color: #606266;
  font-size: 13px;
}

.detail-row span {
  color: #303133;
  font-size: 13px;
}

.human-review {
  margin-top: 12px;
}

.review-header {
  margin-bottom: 12px;
  color: #606266;
}

.review-content {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
</style>
