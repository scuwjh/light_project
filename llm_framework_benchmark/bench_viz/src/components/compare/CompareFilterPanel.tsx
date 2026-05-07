import { Card, Divider, Select, Space, Tag, Typography } from 'antd'
import type { ReactNode } from 'react'
import type {
  CompareFilters,
  CompareMetricDefinition,
} from '../../types/dashboard'

const { Text } = Typography

export interface CompareSelectionState {
  datasetNames: string[]
  modelNames: string[]
  planNames: string[]
  serveNames: string[]
  parallelModes: string[]
  quantSchemes: string[]
  requestModes: string[]
  concurrencyValues: number[]
  metricKeys: string[]
  serverArgs: Record<string, string[]>
  groupByDimension: string
}

interface CompareFilterPanelProps {
  filters: CompareFilters
  metrics: CompareMetricDefinition[]
  value: CompareSelectionState
  onChange: (nextValue: CompareSelectionState) => void
}

function renderSummaryTag(label: string, values: Array<string | number>): ReactNode {
  if (values.length === 0) {
    return <Tag>{label}: 全部</Tag>
  }
  return <Tag color="green">{label}: {values.join(', ')}</Tag>
}

export function CompareFilterPanel({
  filters,
  metrics,
  value,
  onChange,
}: CompareFilterPanelProps) {
  const groupDimensionOptions = [
    { value: '', label: '不分组' },
    { value: 'dataset_name', label: '数据集' },
    { value: 'model_name', label: '原始模型' },
    { value: 'request_mode', label: '请求方式' },
    { value: 'concurrency', label: '并发数' },
    { value: 'plan_name', label: 'Plan' },
    { value: 'serve_name', label: 'Serve' },
    { value: 'parallel_mode', label: '并行模式' },
    { value: 'quant_scheme', label: '量化方案' },
    ...Object.keys(filters.server_args)
      .sort((left, right) => left.localeCompare(right))
      .map((key) => ({
        value: `server_arg:${key}`,
        label: `vLLM 参数 --${key}`,
      })),
  ]
  const selectedGroupDimensionLabel =
    groupDimensionOptions.find(
      (option) => option.value === value.groupByDimension,
    )?.label ?? value.groupByDimension

  return (
    <Card className="dashboard-panel compare-filter-panel" title="筛选条件">
      <Space orientation="vertical" size={14} style={{ width: '100%' }}>
        <Text strong>分组维度</Text>
        <Select
          options={groupDimensionOptions}
          placeholder="选择要横向对比的维度"
          style={{ width: '100%' }}
          value={value.groupByDimension}
          onChange={(groupByDimension) => onChange({ ...value, groupByDimension })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选数据集"
          options={filters.dataset_names.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.datasetNames}
          onChange={(datasetNames) => onChange({ ...value, datasetNames })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选模型"
          options={filters.model_names.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.modelNames}
          onChange={(modelNames) => onChange({ ...value, modelNames })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选请求方式"
          options={filters.request_modes.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.requestModes}
          onChange={(requestModes) => onChange({ ...value, requestModes })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选并发"
          options={filters.concurrency_values.map((item) => ({
            value: item,
            label: String(item),
          }))}
          style={{ width: '100%' }}
          value={value.concurrencyValues}
          onChange={(concurrencyValues) => onChange({ ...value, concurrencyValues })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选 Plan"
          options={filters.plan_names.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.planNames}
          onChange={(planNames) => onChange({ ...value, planNames })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选 Serve"
          options={filters.serve_names.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.serveNames}
          onChange={(serveNames) => onChange({ ...value, serveNames })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选并行模式"
          options={filters.parallel_modes.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.parallelModes}
          onChange={(parallelModes) => onChange({ ...value, parallelModes })}
        />
        <Select
          mode="multiple"
          allowClear
          placeholder="筛选量化方案"
          options={filters.quant_schemes.map((item) => ({ value: item, label: item }))}
          style={{ width: '100%' }}
          value={value.quantSchemes}
          onChange={(quantSchemes) => onChange({ ...value, quantSchemes })}
        />
        <Divider style={{ margin: '4px 0' }} />
        <Text strong>显示哪些指标</Text>
        <Select
          mode="multiple"
          options={metrics.map((metric) => ({
            value: metric.key,
            label: metric.label,
          }))}
          style={{ width: '100%' }}
          value={value.metricKeys}
          onChange={(metricKeys) => onChange({ ...value, metricKeys })}
        />
        {Object.entries(filters.server_args).length > 0 ? (
          <>
            <Divider style={{ margin: '4px 0' }} />
            <Text strong>vLLM 参数</Text>
            {Object.entries(filters.server_args).map(([key, options]) => (
              <Select
                key={key}
                mode="multiple"
                allowClear
                placeholder={`筛选 --${key}`}
                options={options.map((item) => ({ value: item, label: item }))}
                style={{ width: '100%' }}
                value={value.serverArgs[key] ?? []}
                onChange={(selectedValues) =>
                  onChange({
                    ...value,
                    serverArgs: {
                      ...value.serverArgs,
                      [key]: selectedValues,
                    },
                  })
                }
              />
            ))}
          </>
        ) : null}
        <Divider style={{ margin: '4px 0' }} />
        <Space wrap size={[6, 6]}>
          {renderSummaryTag(
            '分组',
            value.groupByDimension ? [selectedGroupDimensionLabel] : [],
          )}
          {renderSummaryTag('Dataset', value.datasetNames)}
          {renderSummaryTag('模型', value.modelNames)}
          {renderSummaryTag('请求方式', value.requestModes)}
          {renderSummaryTag('并发', value.concurrencyValues)}
        </Space>
      </Space>
    </Card>
  )
}
