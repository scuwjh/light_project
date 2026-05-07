import request from '../utils/request'

const API_PREFIX = '/api/v1/records'

export const recordAPI = {
  // Upload JSONL file with progress support
  uploadFile(file, onProgress) {
    const formData = new FormData()
    formData.append('file', file)
    return request.post(`${API_PREFIX}/upload`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      },
      onUploadProgress: (progressEvent) => {
        if (onProgress && progressEvent.total) {
          onProgress({
            loaded: progressEvent.loaded,
            total: progressEvent.total,
            percentage: Math.round((progressEvent.loaded * 100) / progressEvent.total)
          })
        }
      }
    })
  },

  // Get records with filters and pagination
  getRecords(params) {
    return request.get(`${API_PREFIX}/records`, { params })
  },

  // Get grouped records
  getGroupedRecords(params) {
    return request.get(`${API_PREFIX}/grouped`, { params })
  },

  // Get statistics
  getStatistics(params) {
    return request.get(`${API_PREFIX}/statistics`, { params })
  },

  // Get statistics with advanced filter
  getStatisticsAdvanced(filterConfig) {
    return request.post(`${API_PREFIX}/statistics-advanced`, filterConfig)
  },

  // Get filter values
  getFilterValues(field) {
    return request.get(`${API_PREFIX}/filters/values`, {
      params: { field }
    })
  },

  // Get uploaded files
  getUploadedFiles() {
    return request.get(`${API_PREFIX}/uploads`)
  },

  // Delete records
  deleteRecords(params) {
    return request.delete(`${API_PREFIX}/records`, { params })
  },

  // Advanced filter
  advancedFilter(data) {
    return request.post(`${API_PREFIX}/advanced-filter`, data)
  },

  // Multi-level grouping
  multiLevelGroup(data) {
    return request.post(`${API_PREFIX}/multi-level-group`, data)
  },

  // Get field statistics
  getFieldStatistics() {
    return request.get(`${API_PREFIX}/field-stats`)
  },

  // Get badcase trend (订单级badcase率趋势)
  getBadcaseTrend(params) {
    return request.get('/api/v1/analytics/badcase-trend', { params })
  },

  // Get badcase trend with advanced filter (高级筛选的趋势)
  getBadcaseTrendAdvanced(params, filterConfig) {
    return request.post(`/api/v1/analytics/badcase-trend-advanced?granularity=${params.granularity}&level=${params.level}${params.upload_filename ? '&upload_filename=' + params.upload_filename : ''}${params.group_by ? '&group_by=' + params.group_by : ''}`, filterConfig)
  },

  // Get field distribution (字段分布统计)
  getFieldDistribution(params) {
    return request.get('/api/v1/analytics/field-distribution', { params })
  },

  // Get field distribution with advanced filter (高级筛选的字段分布)
  getFieldDistributionAdvanced(params, filterConfig) {
    return request.post(`/api/v1/analytics/field-distribution-advanced?field=${params.field}&level=${params.level}${params.upload_filename ? '&upload_filename=' + params.upload_filename : ''}`, filterConfig)
  },

  // Get order check report (订单检查报告)
  getOrderCheckReport(orderDateStart, orderDateEnd, product, filterConfig) {
    const params = new URLSearchParams({
      order_date_start: orderDateStart,
      order_date_end: orderDateEnd
    })
    if (product) {
      params.append('product', product)
    }
    return request.post(`/api/v1/analytics/order-check?${params.toString()}`, filterConfig || {})
  },

  // Sync uploads directory (扫描并导入uploads目录下的所有JSONL文件)
  syncUploads() {
    return request.post(`${API_PREFIX}/sync-uploads`)
  },

  // Get source file info (获取源文件信息)
  getSourceFileInfo() {
    return request.get(`${API_PREFIX}/source-file-info`)
  },

  // Export data (导出数据)
  exportData() {
    return request.get(`${API_PREFIX}/export`, {
      responseType: 'blob'
    })
  },

  // ========== Filter Preset APIs ==========

  // Save filter preset (保存筛选配置并返回ID)
  saveFilterPreset(config) {
    return request.post('/api/v1/filter-presets/save-preset', config)
  },

  // Load filter preset by ID (根据ID加载筛选配置)
  loadFilterPreset(presetId) {
    return request.get(`/api/v1/filter-presets/load-preset/${presetId}`)
  },

  // List filter presets (获取最近使用的筛选配置列表)
  listFilterPresets(params = {}) {
    return request.get('/api/v1/filter-presets/presets', { params })
  },

  // Update filter preset (更新筛选配置)
  updateFilterPreset(presetId, data) {
    return request.put(`/api/v1/filter-presets/preset/${presetId}`, data)
  },

  // Delete filter preset (删除筛选配置)
  deleteFilterPreset(presetId) {
    return request.delete(`/api/v1/filter-presets/preset/${presetId}`)
  }
}
