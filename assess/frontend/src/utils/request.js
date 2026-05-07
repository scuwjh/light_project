import axios from 'axios'
import { ElMessage } from 'element-plus'

// Create axios instance
const request = axios.create({
  baseURL: '/api/v1',
  timeout: 60000
})

// Request interceptor
request.interceptors.request.use(
  config => {
    console.log('[Request] URL:', config.url)
    console.log('[Request] baseURL:', config.baseURL)
    console.log('[Request] Full URL:', config.baseURL + config.url)
    return config
  },
  error => {
    console.error('Request error:', error)
    return Promise.reject(error)
  }
)

// Response interceptor
request.interceptors.response.use(
  response => {
    return response.data
  },
  error => {
    console.error('Response error:', error)
    const message = error.response?.data?.detail || error.message || 'Unknown error'
    ElMessage.error(message)
    return Promise.reject(error)
  }
)

export default request
