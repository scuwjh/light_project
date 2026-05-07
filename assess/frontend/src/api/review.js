import request from '@/utils/request'

export const getReviewList = (params) => {
  return request({
    url: '/review/list',
    method: 'get',
    params
  })
}

export const getReviewDetail = (evalId) => {
  return request({
    url: `/review/detail/${evalId}`,
    method: 'get'
  })
}

export const updateReview = (evalId, data) => {
  return request({
    url: `/review/update/${evalId}`,
    method: 'put',
    params: data
  })
}
