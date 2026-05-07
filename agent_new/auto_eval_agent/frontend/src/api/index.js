import client from './client'

// Files API
export const filesAPI = {
  // List all files
  list: () => client.get('/files'),

  // Upload a file
  upload: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return client.post('/files/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  // Download a file
  download: (fileId) => client.get(`/files/${fileId}`, { responseType: 'blob' }),
}

// Rules API
export const rulesAPI = {
  // List all rules
  list: () => client.get('/rules'),
}

// Evaluation API
export const evaluationAPI = {
  // Start evaluation
  start: (data) => client.post('/evaluation/start', data),

  // Get task status
  getStatus: (taskId) => client.get(`/evaluation/${taskId}/status`),

  // Download report (Markdown)
  downloadReport: (taskId) => client.get(`/evaluation/${taskId}/report`, {
    responseType: 'blob',
  }),

  // List all reports
  listReports: () => client.get('/evaluation/reports'),

  // Delete a report
  deleteReport: (filename) => client.delete(`/evaluation/reports/${filename}`),
}
