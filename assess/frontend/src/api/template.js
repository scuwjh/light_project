import request from '@/utils/request'

/**
 * Get predefined JSON Schema templates
 * @returns {Promise} - Promise resolving to {templates: [...]}
 */
export function getJsonSchemaTemplates() {
  return request({
    url: '/templates/json-schemas',
    method: 'get'
  })
}

/**
 * Extract field paths from JSON Schema
 * @param {Object} jsonSchema - JSON Schema object to analyze
 * @returns {Promise} - Promise resolving to {paths: [{path, type, description}]}
 */
export function extractSchemaFields(jsonSchema) {
  return request({
    url: '/templates/extract-fields',
    method: 'post',
    data: jsonSchema
  })
}
