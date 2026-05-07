import request from '@/utils/request'

export const getJudgers = (params) => {
  return request({
    url: '/judgers',
    method: 'get',
    params
  })
}

export const getJudger = (judgerId) => {
  return request({
    url: `/judgers/${judgerId}`,
    method: 'get'
  })
}

export const createJudger = (data) => {
  return request({
    url: '/judgers',
    method: 'post',
    data
  })
}

export const updateJudger = (judgerId, data) => {
  return request({
    url: `/judgers/${judgerId}`,
    method: 'put',
    data
  })
}

export const deleteJudger = (judgerId) => {
  return request({
    url: `/judgers/${judgerId}`,
    method: 'delete'
  })
}
