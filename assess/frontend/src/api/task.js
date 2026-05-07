import request from '@/utils/request'

export const getTasks = (params) => {
  return request({
    url: '/tasks',
    method: 'get',
    params
  })
}

export const getTask = (taskId) => {
  return request({
    url: `/tasks/${taskId}`,
    method: 'get'
  })
}

export const createTask = (data) => {
  return request({
    url: '/tasks',
    method: 'post',
    data
  })
}

export const updateTask = (taskId, data) => {
  return request({
    url: `/tasks/${taskId}`,
    method: 'put',
    data
  })
}

export const deleteTask = (taskId) => {
  return request({
    url: `/tasks/${taskId}`,
    method: 'delete'
  })
}
