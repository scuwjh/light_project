import { Fragment } from 'react'
import { Empty, Tooltip } from 'antd'
import type { CaseSummary } from '../../types/dashboard'

export type MatrixMetricKey = 'request_throughput' | 'p99_latency' | 'success_rate'

interface CaseHeatmapProps {
  cases: CaseSummary[]
  metricKey: MatrixMetricKey
  onSelectCase: (caseItem: CaseSummary) => void
  planNames: string[]
  serveNames: string[]
}

function metricValue(caseItem: CaseSummary, metricKey: MatrixMetricKey): number {
  if (metricKey === 'success_rate') {
    return caseItem.success_rate
  }
  return Number(caseItem[metricKey] ?? 0)
}

function metricLabel(caseItem: CaseSummary, metricKey: MatrixMetricKey): string {
  if (metricKey === 'success_rate') {
    return `${(caseItem.success_rate * 100).toFixed(1)}%`
  }
  return metricValue(caseItem, metricKey).toFixed(2)
}

function backgroundColor(caseItem: CaseSummary, metricKey: MatrixMetricKey): string {
  const value = metricValue(caseItem, metricKey)
  if (metricKey === 'p99_latency') {
    const alpha = Math.min(value / 12, 1)
    return `rgba(183, 28, 28, ${0.12 + alpha * 0.78})`
  }
  const alpha = metricKey === 'success_rate' ? value : Math.min(value / 30, 1)
  return `rgba(18, 85, 58, ${0.12 + alpha * 0.78})`
}

export function CaseHeatmap({
  cases,
  metricKey,
  onSelectCase,
  planNames,
  serveNames,
}: CaseHeatmapProps) {
  if (cases.length === 0) {
    return <Empty description="当前筛选条件下没有 case" />
  }

  const caseMap = new Map(
    cases.map((caseItem) => [`${caseItem.serve_name}::${caseItem.plan_name}`, caseItem]),
  )

  return (
    <div className="matrix-grid">
      <div className="matrix-cell matrix-head" />
      {planNames.map((planName) => (
        <div key={planName} className="matrix-cell matrix-head">
          {planName}
        </div>
      ))}
      {serveNames.map((serveName) => (
        <Fragment key={serveName}>
          <div key={`${serveName}-label`} className="matrix-cell matrix-label">
            {serveName}
          </div>
          {planNames.map((planName) => {
            const caseItem = caseMap.get(`${serveName}::${planName}`)
            if (!caseItem) {
              return (
                <div
                  key={`${serveName}-${planName}`}
                  className="matrix-cell matrix-empty"
                />
              )
            }
            return (
              <Tooltip
                key={`${serveName}-${planName}`}
                title={`${caseItem.dataset_name} | ${metricLabel(caseItem, metricKey)}`}
              >
                <button
                  className="matrix-cell matrix-value"
                  onClick={() => onSelectCase(caseItem)}
                  style={{ backgroundColor: backgroundColor(caseItem, metricKey) }}
                  type="button"
                >
                  {metricLabel(caseItem, metricKey)}
                </button>
              </Tooltip>
            )
          })}
        </Fragment>
      ))}
    </div>
  )
}
