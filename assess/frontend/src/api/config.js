import request from '@/utils/request'

export const getConfigOptions = (configType) => {
  return request({
    url: `/configs/options/${configType}`,
    method: 'get'
  })
}

export const listConfigs = (params) => {
  return request({
    url: '/configs',
    method: 'get',
    params
  })
}

export const createConfig = (data) => {
  return request({
    url: '/configs',
    method: 'post',
    data
  })
}

export const updateConfig = (configId, data) => {
  return request({
    url: `/configs/${configId}`,
    method: 'put',
    data
  })
}

export const deleteConfig = (configId) => {
  return request({
    url: `/configs/${configId}`,
    method: 'delete'
  })
}
