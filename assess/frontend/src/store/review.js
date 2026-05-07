import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useReviewStore = defineStore('review', () => {
  const currentTask = ref(null)
  const reviewList = ref([])
  const currentReview = ref(null)

  const filters = ref({
    task_id: '',
    judger_id: '',
    review_status: '',
    conflict_only: false
  })

  const pagination = ref({
    page: 1,
    page_size: 20,
    total: 0
  })

  const setTask = (task) => {
    currentTask.value = task
    filters.value.task_id = task?.task_id || ''
  }

  const setReviewList = (list, total) => {
    reviewList.value = list
    pagination.value.total = total
  }

  const setCurrentReview = (review) => {
    currentReview.value = review
  }

  const updateFilters = (newFilters) => {
    filters.value = { ...filters.value, ...newFilters }
  }

  const resetFilters = () => {
    filters.value = {
      task_id: currentTask.value?.task_id || '',
      judger_id: '',
      review_status: '',
      conflict_only: false
    }
    pagination.value.page = 1
  }

  return {
    currentTask,
    reviewList,
    currentReview,
    filters,
    pagination,
    setTask,
    setReviewList,
    setCurrentReview,
    updateFilters,
    resetFilters
  }
})
