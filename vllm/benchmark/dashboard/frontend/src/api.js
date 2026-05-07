import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

export async function getExperiments() {
  const res = await api.get('/experiments')
  return res.data
}

export async function getSubdirs(experimentName) {
  const res = await api.get(`/experiments/${encodeURIComponent(experimentName)}/subdirs`)
  return res.data
}

export async function getJsonFile(experimentName, subdir, file) {
  const res = await api.get(
    `/experiments/${encodeURIComponent(experimentName)}/subdirs/${encodeURIComponent(subdir)}/files/${encodeURIComponent(file)}`
  )
  return res.data
}

export async function getSummaryCsv(experimentName) {
  const res = await api.get(`/experiments/${encodeURIComponent(experimentName)}/summary-csv`, {
    responseType: 'text',
  })
  return res.data
}
