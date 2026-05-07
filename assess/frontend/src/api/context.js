import request from '@/utils/request'

/**
 * Batch import contexts from JSON/JSONL file
 * @param {Array} contexts - Array of context objects to import
 * @returns {Promise} - Promise resolving to {created_count, ctx_ids, errors}
 */
export function batchImportContexts(contexts) {
  return request({
    url: '/contexts/batch-import',
    method: 'post',
    data: contexts
  })
}

/**
 * Get paginated list of contexts
 * @param {Object} params - Query parameters {page, page_size, tags, keywords}
 * @returns {Promise} - Promise resolving to contexts list
 */
export function getContextsList(params) {
  return request({
    url: '/contexts/list',
    method: 'get',
    params
  })
}
