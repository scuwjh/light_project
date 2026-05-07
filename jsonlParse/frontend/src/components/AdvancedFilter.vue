<template>
  <el-card class="filter-card" shadow="hover">
    <template #header>
      <div class="card-header">
        <div class="card-header-title">高级筛选</div>
        <div class="header-actions">
          <el-dropdown @command="handlePresetCommand" trigger="click">
            <el-button text>
              预设管理 <el-icon class="el-icon--right"><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="save">保存当前条件为预设</el-dropdown-item>
                <el-dropdown-item command="load">加载预设</el-dropdown-item>
                <el-dropdown-item command="manage">管理预设</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button text @click="clearConditions">清空</el-button>
        </div>
      </div>
    </template>

    <!-- 逻辑操作符选择 -->
    <div class="logic-selector" v-if="conditions.length > 1">
      <span class="logic-label">满足条件:</span>
      <el-radio-group v-model="logic">
        <el-radio value="and">所有</el-radio>
        <el-radio value="or">任一</el-radio>
      </el-radio-group>
    </div>

    <!-- 筛选条件列表 -->
    <div class="conditions-list">
      <div
        v-for="(condition, index) in conditions"
        :key="index"
        :class="['condition-item', { 'condition-disabled': !condition.enabled }]"
      >
        <el-row :gutter="10">
          <!-- 字段选择 -->
          <el-col :span="7">
            <el-select
              v-model="condition.field"
              placeholder="选择字段"
              @change="handleFieldChange(condition)"
            >
              <el-option
                v-for="field in availableFields"
                :key="field.value"
                :label="truncateText(field.label, 10)"
                :value="field.value"
              >
                <span :title="field.label">{{ truncateText(field.label, 10) }}</span>
              </el-option>
            </el-select>
          </el-col>

          <!-- 日期字段：显示日期范围选择器 -->
          <template v-if="isDateField(condition.field)">
            <el-col :span="13">
              <el-date-picker
                v-model="condition.dateRange"
                type="daterange"
                range-separator="至"
                start-placeholder="开始日期"
                end-placeholder="结束日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                clearable
                style="width: 100%"
              />
            </el-col>
          </template>

          <!-- 非日期字段：显示操作符和值 -->
          <template v-else>
            <!-- 操作符选择 -->
            <el-col :span="5">
              <el-select
                v-model="condition.operator"
                placeholder="匹配方式"
              >
                <el-option label="等于" value="equals"></el-option>
                <el-option label="不等于" value="not_equals"></el-option>
                <el-option label="包含" value="contains"></el-option>
                <el-option label="不包含" value="not_contains"></el-option>
                <el-option label="为空" value="is_empty"></el-option>
                <el-option label="不为空" value="is_not_empty"></el-option>
              </el-select>
            </el-col>

            <!-- 值输入 -->
            <el-col :span="8">
              <!-- 普通输入框 -->
              <el-input
                v-if="needsValue(condition) && shouldUseInput(condition)"
                v-model="condition.value"
                placeholder="输入值"
                clearable
              />
              <!-- 下拉选择 -->
              <el-select
                v-else-if="needsValue(condition) && !shouldUseInput(condition)"
                v-model="condition.value"
                :multiple="supportsMultiple(condition.operator)"
                :collapse-tags="true"
                :collapse-tags-tooltip="true"
                placeholder="选择值"
                clearable
              >
                <!-- 空值选项 - 只在字段有空值时显示 -->
                <el-option
                  v-if="hasEmptyValue(condition.field)"
                  label="(空)"
                  value="__EMPTY__"
                />
                <el-option
                  v-for="value in getFieldValues(condition.field)"
                  :key="value"
                  :label="truncateText(value, 10)"
                  :value="value"
                >
                  <span :title="value">{{ truncateText(value, 10) }}</span>
                </el-option>
              </el-select>
              <span v-else class="no-value-placeholder">-</span>
            </el-col>
          </template>

          <!-- 操作按钮区 -->
          <el-col :span="4" style="display: flex; gap: 4px; justify-content: space-evenly; align-items: center;">
            <!-- 禁用/启用按钮 -->
            <el-button
              :type="condition.enabled ? 'success' : 'info'"
              :icon="condition.enabled ? 'View' : 'Hide'"
              circle
              @click="toggleCondition(index)"
              :title="condition.enabled ? '点击禁用此条件' : '点击启用此条件'"
              style="margin: 0;"
            />
            <!-- 删除按钮 -->
            <el-button
              type="danger"
              icon="Delete"
              circle
              @click="removeCondition(index)"
              title="删除此条件"
              style="margin: 0;"
            />
          </el-col>
        </el-row>
      </div>
    </div>

    <!-- 按钮组：中心对齐 -->
    <div class="button-group">
      <!-- 添加条件按钮 -->
      <el-button
        type="primary"
        icon="Plus"
        @click="addCondition"
        class="action-button"
      >
        添加条件
      </el-button>

      <!-- 应用筛选按钮 -->
      <el-button
        type="success"
        @click="applyFilter"
        class="action-button"
      >
        应用筛选
      </el-button>

      <!-- 生成订单检查报告按钮 -->
      <el-button
        type="primary"
        @click="performOrderCheck"
        class="action-button"
        :loading="orderCheckLoading"
      >
        生成订单检查报告
      </el-button>
    </div>

    <!-- 订单检查报告对话框 -->
    <el-dialog
      v-model="showOrderCheckDialog"
      title="订单检查报告"
      width="80%"
      :close-on-click-modal="false"
    >
      <div v-if="orderCheckReport" class="order-check-report">
        <!-- 报告标题 -->
        <h3 class="report-title">
          订单检查 {{ orderCheckReport.date_range.start }} 至 {{ orderCheckReport.date_range.end }}
        </h3>

        <!-- 概要信息 -->
        <el-descriptions :column="3" border class="report-summary">
          <el-descriptions-item label="订单总数">
            {{ orderCheckReport.summary.total_orders }} 例
          </el-descriptions-item>
          <el-descriptions-item label="总错误订单">
            {{ orderCheckReport.summary.total_badcase_orders }} 单
          </el-descriptions-item>
          <el-descriptions-item label="错误率">
            {{ orderCheckReport.summary.badcase_rate }}%
          </el-descriptions-item>
        </el-descriptions>

        <!-- ES解读错误 -->
        <el-card shadow="hover" class="error-category" v-if="orderCheckReport.es_interpretation_errors.count > 0">
          <template #header>
            <div class="error-header">
              <span>1. ES解读错误</span>
              <el-tag type="danger">
                {{ orderCheckReport.es_interpretation_errors.count }} 单 ({{ orderCheckReport.es_interpretation_errors.percentage }}%)
              </el-tag>
            </div>
          </template>
          <el-table :data="orderCheckReport.es_interpretation_errors.details" stripe>
            <el-table-column prop="problem_type" label="问题类型" width="200"></el-table-column>
            <el-table-column prop="count" label="数量" width="100"></el-table-column>
            <el-table-column label="原因">
              <template #default="{ row }">
                <el-tag
                  v-for="(reason, idx) in row.reasons"
                  :key="idx"
                  size="small"
                  style="margin: 2px"
                >
                  {{ reason.reason }} ({{ reason.count }})
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>

        <!-- 走流程错误 -->
        <el-card shadow="hover" class="error-category" v-if="orderCheckReport.process_errors.count > 0">
          <template #header>
            <div class="error-header">
              <span>2. 走流程错误</span>
              <el-tag type="warning">
                {{ orderCheckReport.process_errors.count }} 单 ({{ orderCheckReport.process_errors.percentage }}%)
              </el-tag>
            </div>
          </template>
          <el-table :data="orderCheckReport.process_errors.details" stripe>
            <el-table-column prop="problem_type" label="问题类型" width="200"></el-table-column>
            <el-table-column prop="count" label="数量" width="100"></el-table-column>
            <el-table-column label="原因">
              <template #default="{ row }">
                <el-tag
                  v-for="(reason, idx) in row.reasons"
                  :key="idx"
                  size="small"
                  style="margin: 2px"
                >
                  {{ reason.reason }} ({{ reason.count }})
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>

        <!-- 其他问题 -->
        <el-card shadow="hover" class="error-category" v-if="orderCheckReport.other_errors.count > 0">
          <template #header>
            <div class="error-header">
              <span>3. 其他问题</span>
              <el-tag type="info">
                {{ orderCheckReport.other_errors.count }} 单 ({{ orderCheckReport.other_errors.percentage }}%)
              </el-tag>
            </div>
          </template>
          <el-table :data="orderCheckReport.other_errors.details" stripe>
            <el-table-column prop="problem_type" label="问题类型/备注" width="200"></el-table-column>
            <el-table-column prop="count" label="数量" width="100"></el-table-column>
            <el-table-column label="原因">
              <template #default="{ row }">
                <el-tag
                  v-for="(reason, idx) in row.reasons"
                  :key="idx"
                  size="small"
                  style="margin: 2px"
                >
                  {{ reason.reason }} ({{ reason.count }})
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </div>
      <template #footer>
        <el-button @click="showOrderCheckDialog = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 保存预设对话框 -->
    <el-dialog
      v-model="showSavePresetDialog"
      title="保存筛选条件为预设"
      width="500px"
    >
      <el-form :model="presetForm" label-width="80px">
        <el-form-item label="预设名称" required>
          <el-input
            v-model="presetForm.name"
            placeholder="请输入预设名称"
            maxlength="50"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="presetForm.description"
            type="textarea"
            :rows="3"
            placeholder="请输入预设描述（可选）"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showSavePresetDialog = false">取消</el-button>
        <el-button type="primary" @click="savePreset" :loading="presetSaving">保存</el-button>
      </template>
    </el-dialog>

    <!-- 加载预设对话框 -->
    <el-dialog
      v-model="showLoadPresetDialog"
      title="加载筛选条件预设"
      width="700px"
    >
      <el-input
        v-model="presetSearchKeyword"
        placeholder="搜索预设名称或描述"
        clearable
        style="margin-bottom: 15px"
        @input="searchPresets"
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>

      <el-table
        :data="displayedPresets"
        stripe
        max-height="400"
        @row-click="loadPreset"
        style="cursor: pointer"
      >
        <el-table-column prop="name" label="预设名称" min-width="150" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column label="最后使用" width="120" align="center">
          <template #default="{ row }">
            {{ row.last_used ? formatDate(row.last_used) : '未使用' }}
          </template>
        </el-table-column>
      </el-table>
      <div v-if="displayedPresets.length === 0" style="text-align: center; padding: 20px; color: #909399;">
        暂无预设
      </div>
    </el-dialog>

    <!-- 管理预设对话框 -->
    <el-dialog
      v-model="showManagePresetDialog"
      title="管理筛选条件预设"
      width="800px"
    >
      <el-table :data="allPresets" stripe max-height="400">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="name" label="预设名称" min-width="150" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="160" align="center">
          <template #default="{ row }">
            {{ formatDate(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" align="center">
          <template #default="{ row }">
            <el-button
              type="primary"
              size="small"
              @click.stop="editPreset(row)"
            >
              编辑
            </el-button>
            <el-button
              type="danger"
              size="small"
              @click.stop="confirmDeletePreset(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="allPresets.length === 0" style="text-align: center; padding: 20px; color: #909399;">
        暂无预设
      </div>
    </el-dialog>

    <!-- 编辑预设对话框 -->
    <el-dialog
      v-model="showEditPresetDialog"
      title="编辑预设"
      width="500px"
    >
      <el-form :model="editPresetForm" label-width="80px">
        <el-form-item label="预设名称" required>
          <el-input
            v-model="editPresetForm.name"
            placeholder="请输入预设名称"
            maxlength="50"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="editPresetForm.description"
            type="textarea"
            :rows="3"
            placeholder="请输入预设描述（可选）"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showEditPresetDialog = false">取消</el-button>
        <el-button type="primary" @click="updatePreset" :loading="presetUpdating">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { recordAPI } from '../api/record'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Search } from '@element-plus/icons-vue'

const emit = defineEmits(['apply'])

// 字段统计信息
const fieldStats = ref({})

// 可用字段列表
const availableFields = ref([
  { label: 'Badcase', value: 'is_badcase' },
  { label: '问题定位', value: '问题定位' },
  { label: '模型ID', value: 'model_id' },
  { label: '问题类型', value: '问题类型' },
  { label: '阶段', value: 'stage' },
  { label: '产品', value: 'product' },
  { label: '标注人', value: 'anno_by' },
  { label: '消息索引', value: 'msg_idx' },
  { label: 'ES订单', value: 'is_es_order' },
  { label: '订单日期', value: 'order_date' },
  { label: '标注日期', value: 'anno_date' },
  { label: 'AB测试基线', value: 'ab_test_baseline' },
  { label: 'AB测试ES回复', value: 'ab_test_es_reply' },
  { label: 'AB测试奖励', value: 'ab_test_reward' },
  { label: '订单ID', value: 'order_id' },
  { label: '备注', value: '备注' }
])

// 筛选条件
const conditions = ref([])

// 逻辑操作符
const logic = ref('and')

// 订单检查相关
const orderCheckProduct = ref('总订单')
const orderCheckDateRange = ref([])
const orderCheckLoading = ref(false)
const showOrderCheckDialog = ref(false)
const orderCheckReport = ref(null)
const availableProducts = ref([])

// ========== 预设管理相关 ==========
// 对话框状态
const showSavePresetDialog = ref(false)
const showLoadPresetDialog = ref(false)
const showManagePresetDialog = ref(false)
const showEditPresetDialog = ref(false)

// 预设表单
const presetForm = ref({
  name: '',
  description: ''
})

// 编辑预设表单
const editPresetForm = ref({
  id: '',
  name: '',
  description: ''
})

// 预设列表
const allPresets = ref([])
const presetSearchKeyword = ref('')

// 加载状态
const presetSaving = ref(false)
const presetUpdating = ref(false)

// 显示的预设列表（根据搜索关键词过滤）
const displayedPresets = computed(() => {
  if (!presetSearchKeyword.value) {
    return allPresets.value
  }
  const keyword = presetSearchKeyword.value.toLowerCase()
  return allPresets.value.filter(preset =>
    preset.name.toLowerCase().includes(keyword) ||
    (preset.description && preset.description.toLowerCase().includes(keyword))
  )
})

// 加载所有预设
const loadAllPresets = async () => {
  try {
    const response = await recordAPI.listFilterPresets({ limit: 100, sort_by: 'last_used' })
    allPresets.value = response.presets || []
  } catch (error) {
    console.error('Failed to load presets:', error)
    ElMessage.error('加载预设列表失败')
  }
}

// 处理预设管理命令
const handlePresetCommand = (command) => {
  if (command === 'save') {
    if (conditions.value.length === 0) {
      ElMessage.warning('请先添加筛选条件')
      return
    }
    presetForm.value = { name: '', description: '' }
    showSavePresetDialog.value = true
  } else if (command === 'load') {
    loadAllPresets()
    showLoadPresetDialog.value = true
  } else if (command === 'manage') {
    loadAllPresets()
    showManagePresetDialog.value = true
  }
}

// 保存预设
const savePreset = async () => {
  if (!presetForm.value.name.trim()) {
    ElMessage.warning('请输入预设名称')
    return
  }

  presetSaving.value = true
  try {
    // 构建筛选条件（只保存启用的条件）
    const conditionsToSave = conditions.value
      .filter(c => c.enabled)
      .map(c => ({
        field: c.field,
        operator: c.operator,
        value: c.value,
        dateRange: c.dateRange
      }))

    if (conditionsToSave.length === 0) {
      ElMessage.warning('没有可保存的筛选条件')
      return
    }

    // 构建后端期望的格式
    const presetConfig = {
      name: presetForm.value.name,
      description: presetForm.value.description || null,
      // filterConfig 包含实际的筛选条件
      filterConfig: {
        conditions: conditionsToSave,
        logic: logic.value
      }
    }

    const response = await recordAPI.saveFilterPreset(presetConfig)

    ElMessage.success(`预设 "${response.name}" 保存成功，ID: ${response.id}`)
    showSavePresetDialog.value = false
  } catch (error) {
    console.error('Failed to save preset:', error)
    ElMessage.error('保存预设失败')
  } finally {
    presetSaving.value = false
  }
}

// 加载预设
const loadPreset = async (preset) => {
  try {
    const response = await recordAPI.loadFilterPreset(preset.id)

    // 清空当前条件
    conditions.value = []

    // 从config中提取conditions和logic（兼容新旧格式）
    const config = response.config || {}

    // 新格式：filterConfig 包含 conditions 和 logic
    // 旧格式：conditions 和 logic 直接在 config 中
    const filterConfig = config.filterConfig || config
    const presetConditions = filterConfig.conditions || []
    const presetLogic = filterConfig.logic

    // 加载预设条件
    if (presetConditions && presetConditions.length > 0) {
      conditions.value = presetConditions.map(c => ({
        field: c.field,
        operator: c.operator,
        value: c.value || '',
        dateRange: c.dateRange || [],
        enabled: true
      }))
    }

    // 设置逻辑操作符
    logic.value = presetLogic || 'and'

    ElMessage.success(`已加载预设 "${response.name}"`)
    showLoadPresetDialog.value = false
  } catch (error) {
    console.error('Failed to load preset:', error)
    ElMessage.error('加载预设失败')
  }
}

// 搜索预设
const searchPresets = () => {
  // displayedPresets 是 computed 属性，会自动过滤
}

// 编辑预设
const editPreset = (preset) => {
  editPresetForm.value = {
    id: preset.id,
    name: preset.name,
    description: preset.description || ''
  }
  showEditPresetDialog.value = true
}

// 更新预设
const updatePreset = async () => {
  if (!editPresetForm.value.name.trim()) {
    ElMessage.warning('请输入预设名称')
    return
  }

  presetUpdating.value = true
  try {
    await recordAPI.updateFilterPreset(editPresetForm.value.id, {
      name: editPresetForm.value.name,
      description: editPresetForm.value.description || null
    })

    ElMessage.success('预设更新成功')
    showEditPresetDialog.value = false
    loadAllPresets()  // 重新加载列表
  } catch (error) {
    console.error('Failed to update preset:', error)
    ElMessage.error('更新预设失败')
  } finally {
    presetUpdating.value = false
  }
}

// 确认删除预设
const confirmDeletePreset = async (preset) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除预设 "${preset.name}" 吗？此操作不可恢复。`,
      '删除确认',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    await deletePreset(preset.id)
  } catch (error) {
    // 用户取消了删除
  }
}

// 删除预设
const deletePreset = async (presetId) => {
  try {
    await recordAPI.deleteFilterPreset(presetId)
    ElMessage.success('预设已删除')
    loadAllPresets()  // 重新加载列表
  } catch (error) {
    console.error('Failed to delete preset:', error)
    ElMessage.error('删除预设失败')
  }
}

// 格式化日期
const formatDate = (dateStr) => {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  const month = (date.getMonth() + 1).toString().padStart(2, '0')
  const day = date.getDate().toString().padStart(2, '0')
  return `${month}-${day}`
}

// ========== 暴露给父组件的方法 ==========
/**
 * 从外部配置加载筛选条件（用于URL恢复等场景）
 * @param {Object} filterConfig - 筛选配置对象 { conditions: [...], logic: 'and'/'or' }
 */
const loadFilterConfig = (filterConfig) => {
  if (!filterConfig) {
    return
  }

  // 清空当前条件
  conditions.value = []

  // 加载条件
  if (filterConfig.conditions && filterConfig.conditions.length > 0) {
    conditions.value = filterConfig.conditions.map(c => {
      // 处理日期范围字段
      if (c.field && c.field.endsWith('_start')) {
        // 这是日期范围的开始，跳过（会在_end时处理）
        return null
      } else if (c.field && c.field.endsWith('_end')) {
        // 这是日期范围的结束，找到对应的开始
        const baseField = c.field.replace('_end', '')
        const startCondition = filterConfig.conditions.find(sc => sc.field === `${baseField}_start`)
        if (startCondition) {
          return {
            field: baseField,
            operator: 'equals',
            value: '',
            dateRange: [startCondition.value, c.value],
            enabled: true
          }
        }
        return null
      } else {
        // 普通字段
        return {
          field: c.field,
          operator: c.operator,
          value: c.value || '',
          dateRange: [],
          enabled: true
        }
      }
    }).filter(c => c !== null)
  }

  // 设置逻辑操作符
  if (filterConfig.logic) {
    logic.value = filterConfig.logic
  }

  console.log('AdvancedFilter: 已加载外部配置', { conditions: conditions.value, logic: logic.value })
}

// 暴露方法给父组件
defineExpose({
  loadFilterConfig
})

// 加载字段统计信息
const loadFieldStats = async () => {
  try {
    const response = await recordAPI.getFieldStatistics()
    fieldStats.value = response.statistics

    // 提取产品列表
    if (fieldStats.value['product'] && fieldStats.value['product'].unique_values) {
      availableProducts.value = fieldStats.value['product'].unique_values
    }
  } catch (error) {
    console.error('Failed to load field statistics:', error)
  }
}

// 添加筛选条件
const addCondition = () => {
  conditions.value.push({
    field: '',
    operator: 'equals',
    value: '',
    dateRange: [],  // 用于日期范围
    enabled: true   // 默认启用
  })
}

// 删除筛选条件
const removeCondition = (index) => {
  conditions.value.splice(index, 1)
}

// 切换条件启用/禁用
const toggleCondition = (index) => {
  conditions.value[index].enabled = !conditions.value[index].enabled
}

// 清空所有条件
const clearConditions = () => {
  conditions.value = []
  logic.value = 'and'
  // 自动应用空条件，重置到初始状态
  emit('apply', {
    conditions: [],
    logic: 'and'
  })
}

// 判断操作符是否需要值
const needsValue = (condition) => {
  return !['is_empty', 'is_not_empty'].includes(condition.operator)
}

// 判断操作符是否支持多选
const supportsMultiple = (operator) => {
  return ['contains', 'not_contains'].includes(operator)
}

// 判断字段是否为日期类型
const isDateField = (field) => {
  return ['order_date', 'anno_date'].includes(field)
}

// 判断字段是否应该使用输入框
const shouldUseInput = (condition) => {
  if (!condition.field || !fieldStats.value[condition.field]) {
    return true
  }
  return fieldStats.value[condition.field].use_input
}

// 判断字段是否有空值
const hasEmptyValue = (field) => {
  if (!field || !fieldStats.value[field]) {
    return false
  }
  return fieldStats.value[field].has_empty || false
}

// 获取字段的可选值列表
const getFieldValues = (field) => {
  if (!field || !fieldStats.value[field]) {
    return []
  }
  return fieldStats.value[field].unique_values || []
}

// 截断显示字符串（小于等于10字符完整显示，大于10字符只显示前10个）
const truncateText = (text, maxLength = 10) => {
  if (!text) return ''
  const str = String(text)
  if (str.length <= maxLength) {
    return str
  }
  return str.substring(0, maxLength) + '...'
}

// 处理字段变更
const handleFieldChange = (condition) => {
  condition.value = ''
  condition.dateRange = []
}

// 应用筛选
const applyFilter = () => {
  // 验证和转换条件
  const validConditions = []

  for (const c of conditions.value) {
    // 跳过禁用的条件
    if (!c.enabled) continue

    if (!c.field) continue

    // 日期字段处理
    if (isDateField(c.field)) {
      if (!c.dateRange || c.dateRange.length !== 2) continue

      // 为日期范围创建两个条件：start和end
      validConditions.push({
        field: `${c.field}_start`,
        operator: 'equals',
        value: c.dateRange[0]
      })
      validConditions.push({
        field: `${c.field}_end`,
        operator: 'equals',
        value: c.dateRange[1]
      })
    } else {
      // 普通字段处理
      if (!c.operator) continue
      if (needsValue(c) && !c.value) continue

      // 处理多选值：直接传递数组给后端
      if (supportsMultiple(c.operator) && Array.isArray(c.value) && c.value.length > 0) {
        validConditions.push({
          field: c.field,
          operator: c.operator,
          value: c.value  // 直接传递数组
        })
      } else if (supportsMultiple(c.operator) && typeof c.value === 'string' && c.value) {
        // 单个值的情况
        validConditions.push({
          field: c.field,
          operator: c.operator,
          value: c.value
        })
      } else if (!supportsMultiple(c.operator)) {
        // 不支持多选的操作符
        validConditions.push({
          field: c.field,
          operator: c.operator,
          value: c.value
        })
      }
    }
  }

  // 允许空条件，即使没有筛选条件也可以应用
  emit('apply', {
    conditions: validConditions,
    logic: logic.value
  })
}

// 执行订单检查
const performOrderCheck = async () => {
  // 检查是否包含order_date日期范围条件
  const hasOrderDateCondition = conditions.value.some(c => c.field === 'order_date' && c.dateRange && c.dateRange.length === 2)
  if (!hasOrderDateCondition) {
    ElMessage.warning('请添加订单日期范围筛选条件')
    return
  }

  orderCheckLoading.value = true
  try {
    // 构建筛选条件（允许除order_date外的其他条件为空）
    const filterConfig = {
      conditions: conditions.value.map(c => {
        if (isDateField(c.field) && c.dateRange && c.dateRange.length === 2) {
          return [
            { field: `${c.field}_start`, operator: 'equals', value: c.dateRange[0] },
            { field: `${c.field}_end`, operator: 'equals', value: c.dateRange[1] }
          ]
        } else if (!isDateField(c.field) && c.field && c.operator && (needsValue(c) ? c.value : true)) {
          return { field: c.field, operator: c.operator, value: c.value }
        }
        return null
      }).flat().filter(c => c !== null),
      logic: logic.value
    }

    // 从order_date条件中获取日期范围
    const orderDateCondition = conditions.value.find(c => c.field === 'order_date')
    const dateStart = orderDateCondition.dateRange[0]
    const dateEnd = orderDateCondition.dateRange[1]

    const response = await recordAPI.getOrderCheckReport(
      dateStart,
      dateEnd,
      '总订单',  // 默认使用总订单
      filterConfig
    )

    orderCheckReport.value = response
    showOrderCheckDialog.value = true
    ElMessage.success('订单检查报告生成成功')
  } catch (error) {
    console.error('Failed to generate order check report:', error)
    ElMessage.error('订单检查报告生成失败')
  } finally {
    orderCheckLoading.value = false
  }
}

onMounted(() => {
  loadFieldStats()
})
</script>

<style scoped>
.filter-card {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header-title {
  font-weight: 600;
  font-size: 14px;
}

.header-actions {
  display: flex;
  gap: 5px;
}

.logic-selector {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 15px;
  padding: 10px;
  background: #f5f7fa;
  border-radius: 4px;
}

.logic-label {
  font-size: 13px;
  color: #606266;
}

.conditions-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.condition-item {
  padding: 10px;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  background: #fafafa;
  transition: opacity 0.3s ease;
}

/* 禁用状态样式 */
.condition-disabled {
  opacity: 0.5;
  background: #f0f0f0;
}

.no-value-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 24px;
  color: #c0c4cc;
}

/* 按钮组居中对齐 */
.button-group {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  margin-top: 15px;
  width: 100%;
}

.action-button {
  width: 200px;  /* 统一固定宽度，确保完全对齐 */
  margin: 0;     /* 清除Element Plus的默认margin，确保左右对称 */
}

/* 订单检查报告样式 */
.order-check-report {
  padding: 20px;
}

.report-title {
  margin: 0 0 20px 0;
  padding-bottom: 10px;
  border-bottom: 2px solid #409eff;
  font-size: 18px;
  color: #303133;
}

.report-summary {
  margin-bottom: 20px;
}

.error-category {
  margin-top: 20px;
}

.error-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
}
</style>
