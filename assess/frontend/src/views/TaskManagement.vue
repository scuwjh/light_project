<template>
  <div class="task-management">
    <!-- Workflow Steps -->
    <WorkflowSteps :active="0" status="process" style="margin-bottom: 20px" />

    <el-card>
      <template #header>
        <div class="card-header">
          <h2>Task Management</h2>
          <el-button type="primary" @click="showCreateDialog = true">
            Create Task
          </el-button>
        </div>
      </template>

      <el-table :data="tasks" style="width: 100%">
        <el-table-column prop="name" label="Task Name" width="200" />
        <el-table-column prop="desc" label="Description" />
        <el-table-column label="Contexts" width="100">
          <template #default="{ row }">
            {{ row.ctx_ids?.length || 0 }}
          </template>
        </el-table-column>
        <el-table-column label="Judgers" width="100">
          <template #default="{ row }">
            {{ row.judger_ids?.length || 0 }}
          </template>
        </el-table-column>
        <el-table-column label="Actions" width="200">
          <template #default="{ row }">
            <el-button size="small" @click="goToAnnotation(row)">
              Annotate
            </el-button>
            <el-button size="small" type="danger" @click="handleDelete(row)">
              Delete
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- Create Task Dialog -->
    <CreateTaskDialog
      v-model:visible="showCreateDialog"
      @task-created="loadTasks"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getTasks, deleteTask } from '@/api/task'
import CreateTaskDialog from '@/components/CreateTaskDialog.vue'
import WorkflowSteps from '@/components/WorkflowSteps.vue'

const router = useRouter()
const tasks = ref([])
const showCreateDialog = ref(false)

const loadTasks = async () => {
  try {
    const data = await getTasks({ skip: 0, limit: 100 })
    tasks.value = data
  } catch (error) {
    ElMessage.error('Failed to load tasks')
  }
}

const handleDelete = async (task) => {
  try {
    await ElMessageBox.confirm('Are you sure to delete this task?', 'Warning', {
      type: 'warning'
    })
    await deleteTask(task.task_id)
    ElMessage.success('Task deleted successfully')
    loadTasks()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('Failed to delete task')
    }
  }
}

const goToAnnotation = (task) => {
  router.push({ name: 'ManualAnnotation', query: { task_id: task.task_id } })
}

onMounted(() => {
  loadTasks()
})
</script>

<style scoped>
.task-management {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
</style>
