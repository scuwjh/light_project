import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useRecordStore = defineStore('record', () => {
  const records = ref([])
  const statistics = ref(null)
  const currentPage = ref(1)
  const pageSize = ref(50)
  const total = ref(0)
  const loading = ref(false)

  // Filters
  const filters = ref({
    is_badcase: null,
    问题定位: null,
    model_id: null,
    问题类型: null,
    stage: null,
    product: null,
    anno_by: null,
    is_es_order: null,
    order_date: null,
    anno_date: null,
    ab_test_baseline: null,
    upload_filename: null,
    search: null
  })

  // Sorting
  const sortBy = ref('id')
  const sortOrder = ref('desc')

  const setRecords = (data) => {
    records.value = data
  }

  const setStatistics = (data) => {
    statistics.value = data
  }

  const setPage = (page) => {
    currentPage.value = page
  }

  const setTotal = (count) => {
    total.value = count
  }

  const setLoading = (status) => {
    loading.value = status
  }

  const updateFilters = (newFilters) => {
    filters.value = { ...filters.value, ...newFilters }
  }

  const resetFilters = () => {
    filters.value = {
      is_badcase: null,
      问题定位: null,
      model_id: null,
      问题类型: null,
      stage: null,
      product: null,
      anno_by: null,
      is_es_order: null,
      order_date: null,
      anno_date: null,
      ab_test_baseline: null,
      upload_filename: null,
      search: null
    }
  }

  const setSorting = (field, order) => {
    sortBy.value = field
    sortOrder.value = order
  }

  return {
    records,
    statistics,
    currentPage,
    pageSize,
    total,
    loading,
    filters,
    sortBy,
    sortOrder,
    setRecords,
    setStatistics,
    setPage,
    setTotal,
    setLoading,
    updateFilters,
    resetFilters,
    setSorting
  }
})
