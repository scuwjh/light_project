import type {
  DashboardSnapshot,
  MatrixDetailResponse,
  RescanResponse,
  RunDetailResponse,
} from '../types/dashboard'

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

export function fetchDashboardSnapshot(): Promise<DashboardSnapshot> {
  return requestJson<DashboardSnapshot>('/api/snapshot')
}

export function rescanDashboardSnapshot(): Promise<RescanResponse> {
  return requestJson<RescanResponse>('/api/rescan', { method: 'POST' })
}

export function fetchMatrixDetail(matrixId: string): Promise<MatrixDetailResponse> {
  return requestJson<MatrixDetailResponse>(`/api/matrix/${matrixId}`)
}

export function fetchRunDetail(runId: string): Promise<RunDetailResponse> {
  return requestJson<RunDetailResponse>(`/api/run/${runId}`)
}
