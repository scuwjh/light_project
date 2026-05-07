<template>
  <div class="judgers-section">
    <el-form-item label="Select Judgers">
      <el-cascader
        :model-value="judgerIds"
        @update:model-value="handleJudgersChange"
        :options="categorizedJudgers"
        :props="cascaderProps"
        placeholder="Select judgers"
        style="width: 100%"
        :loading="loading"
        clearable
        filterable
        collapse-tags
        collapse-tags-tooltip
        :max-collapse-tags="3"
      />
    </el-form-item>

    <el-form-item v-if="judgerIds && judgerIds.length > 0" label="Selected Judgers">
      <div class="selected-judgers">
        <el-tag
          v-for="judgerId in judgerIds"
          :key="judgerId"
          closable
          @close="removeJudger(judgerId)"
          style="margin-right: 8px; margin-bottom: 8px"
        >
          {{ getJudgerName(judgerId) }}
        </el-tag>
      </div>
    </el-form-item>

    <el-form-item v-if="judgerIds && judgerIds.length > 0" label="Default Judger">
      <el-radio-group
        :model-value="defaultJudger"
        @update:model-value="val => $emit('update:defaultJudger', val)"
      >
        <el-radio
          v-for="judgerId in judgerIds"
          :key="judgerId"
          :label="judgerId"
        >
          {{ getJudgerName(judgerId) }}
        </el-radio>
      </el-radio-group>
    </el-form-item>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getConfigOptions } from '@/api/config'

const props = defineProps({
  judgerIds: {
    type: Array,
    default: () => []
  },
  defaultJudger: {
    type: String,
    default: ''
  }
})

const emit = defineEmits(['update:judgerIds', 'update:defaultJudger'])

const judgerOptions = ref([])
const loading = ref(false)

// Cascader props configuration
const cascaderProps = {
  multiple: true,
  checkStrictly: false,
  value: 'value',
  label: 'label',
  children: 'children',
  emitPath: false
}

// Categorize judgers by series
const categorizeJudgers = (judgers) => {
  const categories = {
    'OpenAI': [],
    'Anthropic': [],
    'Google': [],
    'DeepSeek': [],
    'Qwen': [],
    'ByteDance': [],
    'Moonshot': [],
    'X.AI': [],
    'Baidu': [],
    'Zhipu': [],
    'MiniMax': [],
    'Mistral': [],
    'Others': []
  }

  judgers.forEach(judger => {
    const name = judger.label.toLowerCase()

    if (name.includes('gpt') || name.includes('openai') || name.includes('o3-mini')) {
      categories['OpenAI'].push(judger)
    } else if (name.includes('claude') || name.includes('anthropic')) {
      categories['Anthropic'].push(judger)
    } else if (name.includes('gemini') || name.includes('google')) {
      categories['Google'].push(judger)
    } else if (name.includes('deepseek')) {
      categories['DeepSeek'].push(judger)
    } else if (name.includes('qwen') || name.includes('qwq')) {
      categories['Qwen'].push(judger)
    } else if (name.includes('doubao') || name.includes('bytedance') || name.includes('seed')) {
      categories['ByteDance'].push(judger)
    } else if (name.includes('kimi') || name.includes('moonshot')) {
      categories['Moonshot'].push(judger)
    } else if (name.includes('grok') || name.includes('x-ai')) {
      categories['X.AI'].push(judger)
    } else if (name.includes('ernie') || name.includes('baidu')) {
      categories['Baidu'].push(judger)
    } else if (name.includes('glm') || name.includes('z-ai')) {
      categories['Zhipu'].push(judger)
    } else if (name.includes('minimax') || name.includes('mimo')) {
      categories['MiniMax'].push(judger)
    } else if (name.includes('mistral')) {
      categories['Mistral'].push(judger)
    } else {
      categories['Others'].push(judger)
    }
  })

  return categories
}

// Build cascader tree structure
const categorizedJudgers = computed(() => {
  const categories = categorizeJudgers(judgerOptions.value)

  const result = []

  for (const [categoryName, judgers] of Object.entries(categories)) {
    if (judgers.length > 0) {
      result.push({
        label: `${categoryName} (${judgers.length})`,
        value: categoryName,
        children: judgers.map(judger => ({
          label: judger.label,
          value: judger.value
        }))
      })
    }
  }

  return result
})

const loadJudgerOptions = async () => {
  loading.value = true
  try {
    const result = await getConfigOptions('judger')
    judgerOptions.value = result.options || []
  } catch (error) {
    console.error('Failed to load judgers:', error)
    ElMessage.error('Failed to load judgers')
  } finally {
    loading.value = false
  }
}

const handleJudgersChange = (val) => {
  emit('update:judgerIds', val)

  // Auto-set first as default if none selected
  if (val.length > 0 && !props.defaultJudger) {
    emit('update:defaultJudger', val[0])
  }

  // Clear default if it's no longer in the selected list
  if (val.length > 0 && props.defaultJudger && !val.includes(props.defaultJudger)) {
    emit('update:defaultJudger', val[0])
  }
}

const removeJudger = (judgerId) => {
  const newJudgerIds = props.judgerIds.filter(id => id !== judgerId)
  emit('update:judgerIds', newJudgerIds)

  // Update default judger if the removed one was the default
  if (props.defaultJudger === judgerId && newJudgerIds.length > 0) {
    emit('update:defaultJudger', newJudgerIds[0])
  } else if (newJudgerIds.length === 0) {
    emit('update:defaultJudger', '')
  }
}

const getJudgerName = (judgerId) => {
  const judger = judgerOptions.value.find(j => j.value === judgerId)
  return judger?.label || judgerId
}

onMounted(() => {
  loadJudgerOptions()
})
</script>

<style scoped>
.judgers-section {
  width: 100%;
}

.selected-judgers {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
