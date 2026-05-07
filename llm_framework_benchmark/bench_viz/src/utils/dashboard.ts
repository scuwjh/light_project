import type {
  CaseCompareInfo,
  CaseSummary,
  CompareFilters,
  CompareMetricDefinition,
  CompareSnapshot,
  DashboardSnapshot,
} from '../types/dashboard'

const DEFAULT_COMPARE_METRICS: CompareMetricDefinition[] = [
  {
    key: 'request_throughput',
    label: '吞吐量',
    unit: 'req/s',
    higher_is_better: true,
  },
  {
    key: 'avg_latency',
    label: '推理 Avg',
    unit: 's',
    higher_is_better: false,
  },
  {
    key: 'p50_latency',
    label: '推理 P50',
    unit: 's',
    higher_is_better: false,
  },
  {
    key: 'p90_latency',
    label: '推理 P90',
    unit: 's',
    higher_is_better: false,
  },
  {
    key: 'p99_latency',
    label: '推理 P99',
    unit: 's',
    higher_is_better: false,
  },
  {
    key: 'success_rate',
    label: '成功率',
    unit: '%',
    higher_is_better: true,
  },
]

const MODEL_QUANT_SUFFIX_PATTERNS = [/_w\d+a\d+_[a-z0-9]+$/i, /_(?:fp8|int8|awq)$/i]

function inferRequestMode(planName: string): string {
  if (planName.includes('timeline')) {
    return 'timeline'
  }
  if (planName.includes('fixed_concurrency')) {
    return 'fixed_concurrency'
  }
  return 'unknown'
}

function inferConcurrency(planName: string, requestMode: string): number | null {
  const matcher =
    requestMode === 'timeline'
      ? /(?:^|_)b(\d+)(?:_|$)/
      : /(?:^|_)c(\d+)(?:_|$)/
  const matched = planName.match(matcher)
  return matched ? Number(matched[1]) : null
}

function stripModelQuantSuffix(modelName: string): string {
  let normalizedName = modelName
  while (normalizedName) {
    let updatedName = normalizedName
    MODEL_QUANT_SUFFIX_PATTERNS.forEach((pattern) => {
      updatedName = updatedName.replace(pattern, '')
    })
    if (updatedName === normalizedName) {
      break
    }
    normalizedName = updatedName
  }
  return normalizedName || modelName
}

function normalizeModelName(caseItem: CaseSummary): string {
  const rawValue =
    caseItem.model_id ??
    caseItem.model_root ??
    caseItem.model_name ??
    'unknown'
  const name = rawValue.split('/').filter(Boolean).at(-1) ?? rawValue
  return stripModelQuantSuffix(name)
}

function normalizeCaseCompare(caseItem: CaseSummary): CaseCompareInfo {
  const existingCompare = caseItem.compare
  const requestMode = inferRequestMode(caseItem.plan_name)
  const resolvedRequestMode = existingCompare?.request_mode ?? requestMode
  const concurrency =
    existingCompare?.concurrency ??
    inferConcurrency(caseItem.plan_name, resolvedRequestMode)
  const modelName = normalizeModelName(caseItem)
  const serverArgs = existingCompare?.server_args ?? {}
  return {
    request_mode: resolvedRequestMode,
    concurrency,
    model_name: modelName,
    short_label:
      existingCompare?.short_label ??
      `${caseItem.serve_name} | ${caseItem.plan_name}`,
    full_label: [
      `serve=${caseItem.serve_name}`,
      `model=${modelName}`,
      `dataset=${caseItem.dataset_name}`,
      `plan=${caseItem.plan_name}`,
      `mode=${resolvedRequestMode}`,
      concurrency === null ? 'concurrency=unknown' : `concurrency=${concurrency}`,
      ...Object.entries(serverArgs).map(([key, value]) => `--${key}=${value}`),
    ].join(' | '),
    plan_label: existingCompare?.plan_label ?? caseItem.plan_name,
    server_args: serverArgs,
    filters: {
      dataset_name: caseItem.dataset_name,
      model_name: modelName,
      plan_name: caseItem.plan_name,
      serve_name: caseItem.serve_name,
      request_mode: resolvedRequestMode,
      concurrency,
      parallel_mode: caseItem.parallel_mode,
      quant_scheme: caseItem.quant_scheme,
    },
  }
}

function buildCompareFilters(cases: CaseSummary[]): CompareFilters {
  const serverArgs = new Map<string, Set<string>>()
  const normalizedCases = cases.map(normalizeCaseCompare)
  normalizedCases.forEach((compareInfo) => {
    Object.entries(compareInfo.server_args).forEach(([key, value]) => {
      if (!serverArgs.has(key)) {
        serverArgs.set(key, new Set())
      }
      serverArgs.get(key)?.add(value)
    })
  })

  return {
    dataset_names: [...new Set(cases.map((caseItem) => caseItem.dataset_name))].sort(),
    model_names: [
      ...new Set(
        normalizedCases
          .map((item) => item.model_name)
          .filter((item) => item && item !== 'unknown'),
      ),
    ].sort(),
    plan_names: [...new Set(cases.map((caseItem) => caseItem.plan_name))].sort(),
    serve_names: [...new Set(cases.map((caseItem) => caseItem.serve_name))].sort(),
    parallel_modes: [...new Set(cases.map((caseItem) => caseItem.parallel_mode))].sort(),
    quant_schemes: [...new Set(cases.map((caseItem) => caseItem.quant_scheme))].sort(),
    request_modes: [...new Set(normalizedCases.map((item) => item.request_mode))].sort(),
    concurrency_values: [
      ...new Set(
        normalizedCases
          .map((item) => item.concurrency)
          .filter((value): value is number => typeof value === 'number'),
      ),
    ].sort((left, right) => left - right),
    server_args: Object.fromEntries(
      [...serverArgs.entries()]
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([key, valueSet]) => [key, [...valueSet].sort()]),
    ),
  }
}

export function normalizeDashboardSnapshot(snapshot: DashboardSnapshot): DashboardSnapshot {
  const runByCaseId = new Map(
    snapshot.runs.map((runItem) => [runItem.case_id, runItem] as const),
  )
  const normalizedCases = snapshot.cases.map((caseItem) => {
    const runItem = runByCaseId.get(caseItem.case_id)
    const normalizedModelName = normalizeModelName({
      ...caseItem,
      model_id: caseItem.model_id ?? runItem?.model_id,
      model_root: caseItem.model_root ?? runItem?.model_root,
      model_name: caseItem.model_name ?? runItem?.model_name,
    })

    return {
      ...caseItem,
      model_name: normalizedModelName,
      model_id: caseItem.model_id ?? runItem?.model_id,
      model_root: caseItem.model_root ?? runItem?.model_root,
      compare: normalizeCaseCompare({
        ...caseItem,
        model_name: normalizedModelName,
        model_id: caseItem.model_id ?? runItem?.model_id,
        model_root: caseItem.model_root ?? runItem?.model_root,
      }),
    }
  })
  const derivedCompareFilters = buildCompareFilters(normalizedCases)
  const compare: CompareSnapshot =
    snapshot.compare ?? {
      filters: derivedCompareFilters,
      metrics: DEFAULT_COMPARE_METRICS,
    }

  return {
    ...snapshot,
    cases: normalizedCases,
    compare: {
      filters: {
        ...derivedCompareFilters,
        ...(compare.filters ?? {}),
        model_names: derivedCompareFilters.model_names,
        server_args:
          compare.filters?.server_args ?? derivedCompareFilters.server_args,
      },
      metrics: compare.metrics?.length ? compare.metrics : DEFAULT_COMPARE_METRICS,
    },
  }
}
