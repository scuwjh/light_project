import { Card, Empty, Tag, Typography } from 'antd'
import type { CaseSummary, CompareMetricDefinition } from '../../types/dashboard'

const { Paragraph, Text } = Typography

type MetricValueKey = CompareMetricDefinition['key']

interface CaseGroup {
  groupKey: string
  groupLabel: string
  cases: CaseSummary[]
}

interface MetricBarChartProps {
  groupedCases: CaseGroup[]
  metric: CompareMetricDefinition
  selectedCaseId?: string | null
  onSelectCase: (caseId: string) => void
}

function getMetricValue(caseItem: CaseSummary, metricKey: MetricValueKey): number | null {
  if (metricKey === 'success_rate') {
    return Number((caseItem.success_rate ?? 0) * 100)
  }
  const value = caseItem[metricKey]
  return typeof value === 'number' ? value : null
}

function formatMetricValue(value: number | null, metric: CompareMetricDefinition): string {
  if (value === null) {
    return '-'
  }
  if (metric.key === 'success_rate') {
    return `${value.toFixed(2)}%`
  }
  return `${value.toFixed(2)} ${metric.unit}`.trim()
}

export function MetricBarChart({
  groupedCases,
  metric,
  selectedCaseId,
  onSelectCase,
}: MetricBarChartProps) {
  const groupedRows = groupedCases
    .map((group) => ({
      groupKey: group.groupKey,
      groupLabel: group.groupLabel,
      rows: group.cases
        .map((caseItem) => ({
          caseId: caseItem.case_id,
          shortLabel: caseItem.compare?.short_label ?? caseItem.serve_name,
          fullLabel: caseItem.compare?.full_label ?? caseItem.case_id,
          value: getMetricValue(caseItem, metric.key),
          status: caseItem.status,
        }))
        .filter((row) => row.value !== null)
        .sort((left, right) => {
          const leftValue = left.value ?? 0
          const rightValue = right.value ?? 0
          return metric.higher_is_better ? rightValue - leftValue : leftValue - rightValue
        }),
    }))
    .filter((group) => group.rows.length > 0)

  const maxValue = groupedRows.reduce(
    (currentMax, group) =>
      Math.max(
        currentMax,
        ...group.rows.map((row) => row.value ?? 0),
      ),
    0,
  )
  const rowCount = groupedRows.reduce(
    (currentCount, group) => currentCount + group.rows.length,
    0,
  )

  return (
    <Card
      className="dashboard-panel compare-chart-card"
      title={metric.label}
      extra={<Tag>{rowCount} 个 case</Tag>}
    >
      {groupedRows.length === 0 ? (
        <Empty description="当前筛选条件下没有可展示的数据" />
      ) : (
        <div className="compare-chart-list">
          {groupedRows.map((group) => (
            <div className="compare-group-section" key={`${metric.key}-${group.groupKey}`}>
              <div className="compare-group-header">
                <Text strong>{group.groupLabel}</Text>
                <Tag>{group.rows.length} 个 case</Tag>
              </div>
              <div className="compare-group-rows">
                {group.rows.map((row) => {
                  const value = row.value ?? 0
                  const width =
                    maxValue > 0 ? `${Math.max((value / maxValue) * 100, 6)}%` : '0%'
                  const isActive = row.caseId === selectedCaseId
                  return (
                    <button
                      key={`${metric.key}-${group.groupKey}-${row.caseId}`}
                      type="button"
                      className={`compare-bar-row${isActive ? ' compare-bar-row-active' : ''}`}
                      title={row.fullLabel}
                      onClick={() => onSelectCase(row.caseId)}
                    >
                      <span className="compare-bar-label">
                        <Text ellipsis>{row.shortLabel}</Text>
                      </span>
                      <span className="compare-bar-track">
                        <span
                          className={`compare-bar-fill ${
                            row.status === 'success'
                              ? 'compare-bar-fill-success'
                              : 'compare-bar-fill-failed'
                          }`}
                          style={{ width }}
                        />
                      </span>
                      <span className="compare-bar-value">
                        {formatMetricValue(value, metric)}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
      <Paragraph className="compare-chart-hint" type="secondary">
        默认显示短标签，鼠标悬停可看完整标签，点击柱子联动右侧详情。
      </Paragraph>
    </Card>
  )
}
