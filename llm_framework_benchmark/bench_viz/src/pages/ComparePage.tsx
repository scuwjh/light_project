import { Card, Empty, Space, Tag, Typography } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { CaseDetailPanel } from '../components/compare/CaseDetailPanel'
import {
  CompareFilterPanel,
  type CompareSelectionState,
} from '../components/compare/CompareFilterPanel'
import { MetricBarChart } from '../components/compare/MetricBarChart'
import type { CaseSummary, CompareFilters, DashboardSnapshot } from '../types/dashboard'

const { Paragraph, Text, Title } = Typography

interface ComparePageProps {
  onOpenRun: (runId: string) => void
  snapshot: DashboardSnapshot
}

const DEFAULT_METRIC_KEYS = ['request_throughput', 'p99_latency', 'success_rate']

function parseStringListParam(
  params: URLSearchParams,
  key: string,
): string[] {
  return (params.get(key) ?? '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

function parseNumberListParam(
  params: URLSearchParams,
  key: string,
): number[] {
  return parseStringListParam(params, key)
    .map((item) => Number(item))
    .filter((item) => Number.isFinite(item))
}

function normalizeStringValues(values: string[], allowedValues: string[]): string[] {
  if (allowedValues.length === 0) {
    return values
  }
  const allowedValueSet = new Set(allowedValues)
  return values.filter((value) => allowedValueSet.has(value))
}

function normalizeNumberValues(values: number[], allowedValues: number[]): number[] {
  if (allowedValues.length === 0) {
    return values
  }
  const allowedValueSet = new Set(allowedValues)
  return values.filter((value) => allowedValueSet.has(value))
}

function getCompareQueryParams(hash: string): URLSearchParams {
  const [, query = ''] = hash.split('?')
  return new URLSearchParams(query)
}

function getInitialFiltersFromHash(): CompareSelectionState {
  const params = getCompareQueryParams(window.location.hash)
  const serverArgs: Record<string, string[]> = {}
  params.forEach((value, key) => {
    if (!key.startsWith('sa_')) {
      return
    }
    serverArgs[key.replace(/^sa_/, '')] = value
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean)
  })
  return {
    datasetNames: parseStringListParam(params, 'datasets'),
    modelNames: parseStringListParam(params, 'models'),
    planNames: parseStringListParam(params, 'plans'),
    serveNames: parseStringListParam(params, 'serves'),
    parallelModes: parseStringListParam(params, 'parallel_modes'),
    quantSchemes: parseStringListParam(params, 'quant_schemes'),
    requestModes: parseStringListParam(params, 'request_modes'),
    concurrencyValues: parseNumberListParam(params, 'concurrency'),
    metricKeys: parseStringListParam(params, 'metrics'),
    serverArgs,
    groupByDimension: params.get('group') ?? '',
  }
}

function normalizeFiltersWithSnapshot(
  filters: CompareSelectionState,
  compareFilters: CompareFilters,
  metricKeys: string[],
): CompareSelectionState {
  const normalizedServerArgs = Object.fromEntries(
    Object.entries(filters.serverArgs)
      .filter(([key]) => key in compareFilters.server_args)
      .map(([key, values]) => [
        key,
        normalizeStringValues(values, compareFilters.server_args[key] ?? []),
      ]),
  )
  const allowedGroupDimensions = new Set([
    '',
    'dataset_name',
    'model_name',
    'request_mode',
    'concurrency',
    'plan_name',
    'serve_name',
    'parallel_mode',
    'quant_scheme',
    ...Object.keys(compareFilters.server_args).map((key) => `server_arg:${key}`),
  ])

  return {
    datasetNames: normalizeStringValues(
      filters.datasetNames,
      compareFilters.dataset_names,
    ),
    modelNames: normalizeStringValues(filters.modelNames, compareFilters.model_names),
    planNames: normalizeStringValues(filters.planNames, compareFilters.plan_names),
    serveNames: normalizeStringValues(filters.serveNames, compareFilters.serve_names),
    parallelModes: normalizeStringValues(
      filters.parallelModes,
      compareFilters.parallel_modes,
    ),
    quantSchemes: normalizeStringValues(
      filters.quantSchemes,
      compareFilters.quant_schemes,
    ),
    requestModes: normalizeStringValues(
      filters.requestModes,
      compareFilters.request_modes,
    ),
    concurrencyValues: normalizeNumberValues(
      filters.concurrencyValues,
      compareFilters.concurrency_values,
    ),
    metricKeys:
      filters.metricKeys.length === 0
        ? DEFAULT_METRIC_KEYS
        : normalizeStringValues(filters.metricKeys, metricKeys),
    serverArgs: normalizedServerArgs,
    groupByDimension: allowedGroupDimensions.has(filters.groupByDimension)
      ? filters.groupByDimension
      : '',
  }
}

function serializeFiltersToHash(filters: CompareSelectionState): string {
  const params = new URLSearchParams()
  if (filters.datasetNames.length > 0) {
    params.set('datasets', filters.datasetNames.join(','))
  }
  if (filters.modelNames.length > 0) {
    params.set('models', filters.modelNames.join(','))
  }
  if (filters.planNames.length > 0) {
    params.set('plans', filters.planNames.join(','))
  }
  if (filters.serveNames.length > 0) {
    params.set('serves', filters.serveNames.join(','))
  }
  if (filters.parallelModes.length > 0) {
    params.set('parallel_modes', filters.parallelModes.join(','))
  }
  if (filters.quantSchemes.length > 0) {
    params.set('quant_schemes', filters.quantSchemes.join(','))
  }
  if (filters.requestModes.length > 0) {
    params.set('request_modes', filters.requestModes.join(','))
  }
  if (filters.concurrencyValues.length > 0) {
    params.set('concurrency', filters.concurrencyValues.join(','))
  }
  if (filters.metricKeys.length > 0) {
    params.set('metrics', filters.metricKeys.join(','))
  }
  if (filters.groupByDimension) {
    params.set('group', filters.groupByDimension)
  }
  Object.entries(filters.serverArgs)
    .filter(([, values]) => values.length > 0)
    .sort(([left], [right]) => left.localeCompare(right))
    .forEach(([key, values]) => {
      params.set(`sa_${key}`, values.join(','))
    })

  const query = params.toString()
  return query ? `#/compare?${query}` : '#/compare'
}

function areFiltersEqual(
  left: CompareSelectionState,
  right: CompareSelectionState,
): boolean {
  return serializeFiltersToHash(left) === serializeFiltersToHash(right)
}

function matchesSelection(targetValues: string[], actualValue: string): boolean {
  return targetValues.length === 0 || targetValues.includes(actualValue)
}

function matchesNumberSelection(
  targetValues: number[],
  actualValue?: number | null,
): boolean {
  return (
    targetValues.length === 0 ||
    (typeof actualValue === 'number' && targetValues.includes(actualValue))
  )
}

function matchesServerArgs(
  selectedServerArgs: Record<string, string[]>,
  actualServerArgs: Record<string, string>,
): boolean {
  return Object.entries(selectedServerArgs).every(([key, selectedValues]) => {
    if (selectedValues.length === 0) {
      return true
    }
    return selectedValues.includes(actualServerArgs[key] ?? '')
  })
}

function getGroupDimensionLabel(groupByDimension: string): string {
  const dimensionLabelMap: Record<string, string> = {
    dataset_name: '数据集',
    model_name: '原始模型',
    request_mode: '请求方式',
    concurrency: '并发数',
    plan_name: 'Plan',
    serve_name: 'Serve',
    parallel_mode: '并行模式',
    quant_scheme: '量化方案',
  }
  if (groupByDimension.startsWith('server_arg:')) {
    return `vLLM 参数 ${groupByDimension.replace('server_arg:', '--')}`
  }
  return dimensionLabelMap[groupByDimension] ?? groupByDimension
}

function getGroupValue(caseItem: CaseSummary, groupByDimension: string): string {
  const compareInfo = caseItem.compare
  if (!compareInfo || !groupByDimension) {
    return '全部'
  }
  if (groupByDimension === 'dataset_name') {
    return caseItem.dataset_name
  }
  if (groupByDimension === 'model_name') {
    return compareInfo.model_name
  }
  if (groupByDimension === 'request_mode') {
    return compareInfo.request_mode
  }
  if (groupByDimension === 'concurrency') {
    return compareInfo.concurrency === null || compareInfo.concurrency === undefined
      ? 'unknown'
      : String(compareInfo.concurrency)
  }
  if (groupByDimension === 'plan_name') {
    return caseItem.plan_name
  }
  if (groupByDimension === 'serve_name') {
    return caseItem.serve_name
  }
  if (groupByDimension === 'parallel_mode') {
    return caseItem.parallel_mode
  }
  if (groupByDimension === 'quant_scheme') {
    return caseItem.quant_scheme
  }
  if (groupByDimension.startsWith('server_arg:')) {
    const serverArgKey = groupByDimension.replace('server_arg:', '')
    return compareInfo.server_args[serverArgKey] ?? 'unknown'
  }
  return 'unknown'
}

function buildGroupLabel(groupByDimension: string, groupValue: string): string {
  if (!groupByDimension) {
    return '当前结果'
  }
  if (groupByDimension.startsWith('server_arg:')) {
    return `${groupByDimension.replace('server_arg:', '--')}=${groupValue}`
  }
  return `${getGroupDimensionLabel(groupByDimension)}=${groupValue}`
}

function buildGroupedCases(
  cases: CaseSummary[],
  groupByDimension: string,
): Array<{ groupKey: string; groupLabel: string; cases: CaseSummary[] }> {
  if (!groupByDimension) {
    return [{ groupKey: 'all', groupLabel: '当前结果', cases }]
  }

  const groupedCaseMap = new Map<string, CaseSummary[]>()
  cases.forEach((caseItem) => {
    const groupValue = getGroupValue(caseItem, groupByDimension)
    const groupedCases = groupedCaseMap.get(groupValue) ?? []
    groupedCases.push(caseItem)
    groupedCaseMap.set(groupValue, groupedCases)
  })

  return [...groupedCaseMap.entries()]
    .sort(([left], [right]) => {
      if (groupByDimension === 'concurrency') {
        const leftValue = Number(left)
        const rightValue = Number(right)
        if (!Number.isNaN(leftValue) && !Number.isNaN(rightValue)) {
          return leftValue - rightValue
        }
      }
      return left.localeCompare(right)
    })
    .map(([groupKey, groupedCases]) => ({
      groupKey,
      groupLabel: buildGroupLabel(groupByDimension, groupKey),
      cases: groupedCases,
    }))
}

function buildSelectionSummary(filters: CompareSelectionState): string[] {
  const summary: string[] = []
  if (filters.groupByDimension) {
    summary.push(`group=${getGroupDimensionLabel(filters.groupByDimension)}`)
  }
  if (filters.datasetNames.length > 0) {
    summary.push(`dataset=${filters.datasetNames.join(',')}`)
  }
  if (filters.modelNames.length > 0) {
    summary.push(`model=${filters.modelNames.join(',')}`)
  }
  if (filters.requestModes.length > 0) {
    summary.push(`mode=${filters.requestModes.join(',')}`)
  }
  if (filters.concurrencyValues.length > 0) {
    summary.push(`concurrency=${filters.concurrencyValues.join(',')}`)
  }
  if (filters.parallelModes.length > 0) {
    summary.push(`parallel=${filters.parallelModes.join(',')}`)
  }
  if (filters.quantSchemes.length > 0) {
    summary.push(`quant=${filters.quantSchemes.join(',')}`)
  }
  if (filters.planNames.length > 0) {
    summary.push(`plan=${filters.planNames.join(',')}`)
  }
  if (filters.serveNames.length > 0) {
    summary.push(`serve=${filters.serveNames.join(',')}`)
  }
  Object.entries(filters.serverArgs).forEach(([key, values]) => {
    if (values.length > 0) {
      summary.push(`--${key}=${values.join(',')}`)
    }
  })
  return summary
}

export function ComparePage({ onOpenRun, snapshot }: ComparePageProps) {
  const [filters, setFilters] = useState<CompareSelectionState>(() =>
    getInitialFiltersFromHash(),
  )
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null)

  // `snapshot.compare.filters` 和 `snapshot.compare.metrics` 是 compare 页的主数据源。
  // 图表默认显示 `short_label`，hover/详情面板展示 `full_label`。
  const compareFilters = snapshot.compare?.filters
  const compareMetrics = snapshot.compare?.metrics ?? []
  const groupByDimension = filters.groupByDimension
  const metricKeys = useMemo(
    () => compareMetrics.map((metric) => metric.key),
    [compareMetrics],
  )
  const metricKeySignature = metricKeys.join(',')

  useEffect(() => {
    if (!compareFilters) {
      return
    }
    const nextFilters = normalizeFiltersWithSnapshot(
      getInitialFiltersFromHash(),
      compareFilters,
      metricKeys,
    )
    setFilters((currentFilters) =>
      areFiltersEqual(currentFilters, nextFilters) ? currentFilters : nextFilters,
    )
  }, [compareFilters, metricKeySignature])

  useEffect(() => {
    const nextHash = serializeFiltersToHash(filters)
    if (window.location.hash === nextHash) {
      return
    }
    const nextUrl = new URL(window.location.href)
    nextUrl.hash = nextHash.slice(1)
    window.history.replaceState(null, '', nextUrl.toString())
  }, [filters])

  const filteredCases = useMemo(() => {
    return snapshot.cases.filter((caseItem) => {
      const compareInfo = caseItem.compare
      if (!compareInfo) {
        return false
      }
      return (
        matchesSelection(filters.datasetNames, caseItem.dataset_name) &&
        matchesSelection(filters.modelNames, compareInfo.model_name) &&
        matchesSelection(filters.planNames, caseItem.plan_name) &&
        matchesSelection(filters.serveNames, caseItem.serve_name) &&
        matchesSelection(filters.parallelModes, caseItem.parallel_mode) &&
        matchesSelection(filters.quantSchemes, caseItem.quant_scheme) &&
        matchesSelection(filters.requestModes, compareInfo.request_mode) &&
        matchesNumberSelection(filters.concurrencyValues, compareInfo.concurrency) &&
        matchesServerArgs(filters.serverArgs, compareInfo.server_args)
      )
    })
  }, [filters, snapshot.cases])

  const groupedCases = useMemo(
    () => buildGroupedCases(filteredCases, groupByDimension),
    [filteredCases, groupByDimension],
  )

  useEffect(() => {
    if (filteredCases.length === 0) {
      setSelectedCaseId(null)
      return
    }
    if (
      !selectedCaseId ||
      !filteredCases.some((caseItem) => caseItem.case_id === selectedCaseId)
    ) {
      setSelectedCaseId(filteredCases[0].case_id)
    }
  }, [filteredCases, selectedCaseId])

  const visibleMetrics = useMemo(
    () =>
      compareMetrics.filter((metric) =>
        filters.metricKeys.length === 0
          ? true
          : filters.metricKeys.includes(metric.key),
      ),
    [compareMetrics, filters.metricKeys],
  )

  const selectedCase =
    filteredCases.find((caseItem) => caseItem.case_id === selectedCaseId) ?? null
  const selectionSummary = buildSelectionSummary(filters)

  if (!compareFilters || compareMetrics.length === 0) {
    return <Empty description="当前快照还没有 compare 数据，请先重新扫描。" />
  }

  return (
    <div className="compare-layout">
      <aside className="compare-sidebar">
        <CompareFilterPanel
          filters={compareFilters}
          metrics={compareMetrics}
          value={filters}
          onChange={(nextFilters) =>
            setFilters(
              normalizeFiltersWithSnapshot(nextFilters, compareFilters, metricKeys),
            )
          }
        />
      </aside>
      <section className="compare-main">
        <Card className="dashboard-panel compare-summary-card">
          <Text className="dashboard-eyebrow">完整 Case 横向对比</Text>
          <Title level={3}>先筛组合，再对某一个维度做 group 对比</Title>
          <Paragraph>
            当前命中 {filteredCases.length} 个完整 case，
            {groupByDimension
              ? `按 ${getGroupDimensionLabel(groupByDimension)} 分成 ${groupedCases.length} 组。`
              : '当前还没有启用分组。'}
            默认横轴显示短标签，hover 看全标签，点击柱子看完整明细。
          </Paragraph>
          <Space wrap size={[8, 8]}>
            {selectionSummary.length === 0 ? <Tag>当前为全部 case</Tag> : null}
            {selectionSummary.map((item) => (
              <Tag color="green" key={item}>
                {item}
              </Tag>
            ))}
          </Space>
        </Card>

        {filteredCases.length === 0 ? (
          <Card className="dashboard-panel">
            <Empty description="没有匹配的 case，调整左侧筛选条件后再试。" />
          </Card>
        ) : (
          <div className="compare-chart-grid">
            {visibleMetrics.map((metric) => (
              <MetricBarChart
                key={metric.key}
                groupedCases={groupedCases}
                metric={metric}
                onSelectCase={setSelectedCaseId}
                selectedCaseId={selectedCaseId}
              />
            ))}
          </div>
        )}
      </section>
      <aside className="compare-detail">
        <CaseDetailPanel caseItem={selectedCase} onOpenRun={onOpenRun} />
      </aside>
    </div>
  )
}
