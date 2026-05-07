export interface DashboardMeta {
  generated_at: string
  outputs_dir: string
  matrix_count: number
  run_count: number
  schema_version: string
}

export interface OverviewSummary {
  recommended_case_id: string | null
  highest_risk_case_id: string | null
}

export interface MatrixSummary {
  matrix_id: string
  started_at?: string
  finished_at?: string
  serve_list_file?: string
  dataset_names: string[]
  plan_names: string[]
  total_cases?: number
  success_cases?: number
  failed_cases?: number
  case_ids: string[]
}

export interface GpuSummary {
  available?: boolean
  overall?: Record<string, number>
  per_gpu?: Array<Record<string, number>>
}

export interface CaseCompareInfo {
  request_mode: string
  concurrency?: number | null
  model_name: string
  short_label: string
  full_label: string
  plan_label: string
  server_args: Record<string, string>
  filters: {
    dataset_name: string
    model_name: string
    plan_name: string
    serve_name: string
    request_mode: string
    concurrency?: number | null
    parallel_mode: string
    quant_scheme: string
  }
}

export interface CompareMetricDefinition {
  key:
    | 'request_throughput'
    | 'avg_latency'
    | 'p50_latency'
    | 'p90_latency'
    | 'p99_latency'
    | 'success_rate'
  label: string
  unit: string
  higher_is_better: boolean
}

export interface CompareFilters {
  dataset_names: string[]
  model_names: string[]
  plan_names: string[]
  serve_names: string[]
  parallel_modes: string[]
  quant_schemes: string[]
  request_modes: string[]
  concurrency_values: number[]
  server_args: Record<string, string[]>
}

export interface CompareSnapshot {
  filters: CompareFilters
  metrics: CompareMetricDefinition[]
}

export interface CaseSummary {
  case_id: string
  serve_name: string
  dataset_name: string
  plan_name: string
  model_name?: string
  model_id?: string
  model_root?: string
  parallel_mode: string
  quant_scheme: string
  status: string
  run_ids: string[]
  failure_reason?: string | null
  failure_message?: string | null
  request_count?: number | null
  success_count?: number | null
  failure_count?: number | null
  success_rate: number
  avg_latency?: number | null
  p50_latency?: number | null
  p90_latency?: number | null
  p99_latency?: number | null
  request_throughput?: number | null
  token_throughput?: number | null
  gpu_summary?: GpuSummary | null
  gpu_balance_score?: number | null
  tags: string[]
  compare?: CaseCompareInfo
}

export interface RunSummary {
  run_id: string
  case_id: string
  serve_name: string
  dataset_name: string
  plan_name: string
  model_name?: string
  parallel_mode: string
  quant_scheme: string
  model_id?: string
  model_root?: string
  started_at?: string
  finished_at?: string
  request_mode?: string
  concurrency?: number | null
  request_count?: number
  success_count?: number
  failure_count?: number
  success_rate: number
  avg_latency?: number | null
  p50_latency?: number | null
  p90_latency?: number | null
  p99_latency?: number | null
  request_throughput?: number | null
  token_throughput?: number | null
  gpu_summary?: GpuSummary | null
  gpu_balance_score?: number | null
  tags: string[]
  resolved_server_args?: Record<string, string>
  server_config: Record<string, unknown>
  output_files: Record<string, string>
}

export interface DashboardSnapshot {
  meta: DashboardMeta
  overview: OverviewSummary
  matrices: MatrixSummary[]
  cases: CaseSummary[]
  runs: RunSummary[]
  dimensions: {
    parallel_modes: string[]
    quant_schemes: string[]
    dataset_names: string[]
    model_names: string[]
    plan_names: string[]
    serve_names: string[]
  }
  compare?: CompareSnapshot
}

export interface MatrixDetailResponse {
  matrix: MatrixSummary
  cases: CaseSummary[]
}

export interface RunDetailResponse {
  run: RunSummary
}

export interface RescanResponse {
  snapshot_path: string
  snapshot: DashboardSnapshot
}
