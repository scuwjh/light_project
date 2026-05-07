import request from '@/utils/request'

export const getAnnotationList = (params) => {
  return request({
    url: '/annotation/list',
    method: 'get',
    params
  })
}

export const getAnnotationDetail = (ctxId, respId) => {
  return request({
    url: `/annotation/detail/${ctxId}/${respId}`,
    method: 'get'
  })
}

export const saveAnnotation = (data) => {
  return request({
    url: '/annotation/save',
    method: 'post',
    data
  })
}

export const updateAnnotation = (evalId, data) => {
  return request({
    url: `/annotation/update/${evalId}`,
    method: 'put',
    data
  })
}

// ============ New endpoints for redesigned annotation page ============

export const getContextsList = (params) => {
  return request({
    url: '/annotation/contexts/list',
    method: 'get',
    params
  })
}

export const getResponsesByContext = (ctxId) => {
  return request({
    url: `/annotation/responses/${ctxId}`,
    method: 'get'
  })
}

export const createResponse = (data) => {
  return request({
    url: '/annotation/responses/create',
    method: 'post',
    data
  })
}

export const importResponse = (data) => {
  return request({
    url: '/annotation/responses/import',
    method: 'post',
    data
  })
}

export const updateContextNote = (ctxId, note) => {
  return request({
    url: `/annotation/contexts/${ctxId}/note`,
    method: 'put',
    data: { note }
  })
}

export const updateResponseNote = (respId, note) => {
  return request({
    url: `/annotation/responses/${respId}/note`,
    method: 'put',
    data: { note }
  })
}

export const judgeResponse = (data) => {
  return request({
    url: '/annotation/responses/judge',
    method: 'post',
    data
  })
}

export const getContextDetail = (ctxId) => {
  return request({
    url: `/annotation/context/${ctxId}`,
    method: 'get'
  })
}

export const updateHumanReview = (evalId, data) => {
  return request({
    url: `/annotation/evaluations/${evalId}/human-review`,
    method: 'post',
    data
  })
}

export const createHumanAnnotation = (data) => {
  return request({
    url: '/annotation/human-annotations/create',
    method: 'post',
    data
  })
}
