<template>
  <el-dialog
    v-model="visible"
    :title="title || 'JSON 查看器'"
    width="70%"
    top="5vh"
    destroy-on-close
  >
    <div class="json-viewer">
      <pre>{{ formattedJson }}</pre>
    </div>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button type="primary" @click="copyJson">复制</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  visible: { type: Boolean, required: true },
  title: { type: String, default: '' },
  data: { type: [Object, Array], default: () => null }
})

const emit = defineEmits(['update:visible'])

const visible = computed({
  get: () => props.visible,
  set: (v) => emit('update:visible', v)
})

const formattedJson = computed(() => {
  if (!props.data) return ''
  return JSON.stringify(props.data, null, 2)
})

function copyJson() {
  navigator.clipboard.writeText(formattedJson.value).then(() => {
    ElMessage.success('已复制到剪贴板')
  })
}
</script>

<style scoped>
.json-viewer {
  background: #f8f9fa;
  border-radius: 6px;
  padding: 16px;
  max-height: 60vh;
  overflow: auto;
}
.json-viewer pre {
  margin: 0;
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 13px;
  color: #333;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
