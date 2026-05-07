<template>
  <el-card class="filter-card" shadow="hover">
    <template #header>
      <div class="card-header">
        <div class="card-header-title">多级分组</div>
        <el-button text @click="clearGroups">清空</el-button>
      </div>
    </template>

    <div class="group-hint" v-if="groupConfigs.length === 0">
      <el-text type="info">
        支持最多3级分组，数据将按分组字段层级展示
      </el-text>
    </div>

    <!-- 分组配置列表 -->
    <div class="group-list">
      <div
        v-for="(config, index) in groupConfigs"
        :key="index"
        class="group-item"
      >
        <div class="group-level-label">第{{ index + 1 }}级分组</div>
        <el-row :gutter="10">
          <!-- 字段选择 -->
          <el-col :span="14">
            <el-select
              v-model="config.field"
              placeholder="选择分组字段"
            >
              <el-option
                v-for="field in availableGroupFields"
                :key="field.value"
                :label="field.label"
                :value="field.value"
              />
            </el-select>
          </el-col>

          <!-- 排序选择 -->
          <el-col :span="7">
            <el-select
              v-model="config.order"
              placeholder="排序"
            >
              <el-option label="升序" value="asc"></el-option>
              <el-option label="降序" value="desc"></el-option>
            </el-select>
          </el-col>

          <!-- 删除按钮 -->
          <el-col :span="3">
            <el-button
              type="danger"
              icon="Delete"
              circle
              @click="removeGroup(index)"
            />
          </el-col>
        </el-row>
      </div>
    </div>

    <!-- 按钮组：中心对齐 -->
    <div class="button-group">
      <!-- 添加分组按钮 -->
      <el-button
        type="primary"
        icon="Plus"
        @click="addGroup"
        class="action-button"
        :disabled="groupConfigs.length >= 3"
      >
        添加分组 ({{ groupConfigs.length }}/3)
      </el-button>

      <!-- 应用分组按钮 -->
      <el-button
        type="success"
        @click="applyGrouping"
        class="action-button"
        :disabled="groupConfigs.length === 0 || !allGroupsValid"
      >
        应用分组
      </el-button>

      <!-- 取消分组按钮 -->
      <el-button
        v-if="groupConfigs.length > 0"
        @click="cancelGrouping"
        class="action-button"
      >
        取消分组
      </el-button>
    </div>
  </el-card>
</template>

<script setup>
import { ref, computed } from 'vue'

const emit = defineEmits(['apply', 'cancel'])

// 可用的分组字段
const availableGroupFields = ref([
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

// 分组配置列表
const groupConfigs = ref([])

// 检查所有分组是否有效
const allGroupsValid = computed(() => {
  return groupConfigs.value.every(config => config.field && config.order)
})

// 添加分组
const addGroup = () => {
  if (groupConfigs.value.length < 3) {
    groupConfigs.value.push({
      field: '',
      order: 'asc'
    })
  }
}

// 删除分组
const removeGroup = (index) => {
  groupConfigs.value.splice(index, 1)
}

// 清空所有分组
const clearGroups = () => {
  groupConfigs.value = []
  // 自动取消分组，重置到初始状态
  emit('cancel')
}

// 应用分组
const applyGrouping = () => {
  // 验证分组配置
  const validGroups = groupConfigs.value.filter(g => g.field && g.order)

  if (validGroups.length === 0) {
    return
  }

  emit('apply', {
    group_configs: validGroups
  })
}

// 取消分组
const cancelGrouping = () => {
  emit('cancel')
}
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

.group-hint {
  padding: 10px;
  background: #f0f9ff;
  border-radius: 4px;
  margin-bottom: 15px;
  text-align: center;
}

.group-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.group-item {
  padding: 10px;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  background: #fafafa;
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

.group-level-label {
  font-size: 12px;
  color: #409eff;
  font-weight: 600;
  margin-bottom: 8px;
}
</style>
