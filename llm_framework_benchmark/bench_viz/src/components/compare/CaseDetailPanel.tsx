import { Button, Card, Descriptions, Empty, Space, Tag, Typography } from 'antd'
import type { CaseSummary } from '../../types/dashboard'

const { Paragraph, Text } = Typography

interface CaseDetailPanelProps {
  caseItem: CaseSummary | null
  onOpenRun: (runId: string) => void
}

function formatValue(value: number | null | undefined, suffix = ''): string {
  if (typeof value !== 'number') {
    return '-'
  }
  return `${value.toFixed(2)}${suffix}`
}

export function CaseDetailPanel({ caseItem, onOpenRun }: CaseDetailPanelProps) {
  if (!caseItem) {
    return (
      <Card className="dashboard-panel" title="完整 Case 详情">
        <Empty description="点击任意柱子查看完整标签与明细" />
      </Card>
    )
  }

  return (
    <Card className="dashboard-panel compare-detail-panel" title="完整 Case 详情">
      <Space orientation="vertical" size={12} style={{ width: '100%' }}>
        <div>
          <Text className="dashboard-eyebrow">完整标签</Text>
          <Paragraph className="compare-full-label">{caseItem.compare?.full_label}</Paragraph>
        </div>
        <Descriptions bordered column={1} size="small">
          <Descriptions.Item label="Serve">{caseItem.serve_name}</Descriptions.Item>
          <Descriptions.Item label="Dataset">{caseItem.dataset_name}</Descriptions.Item>
          <Descriptions.Item label="Plan">{caseItem.plan_name}</Descriptions.Item>
          <Descriptions.Item label="请求方式">
            {caseItem.compare?.request_mode ?? '-'}
          </Descriptions.Item>
          <Descriptions.Item label="并发">
            {caseItem.compare?.concurrency ?? '-'}
          </Descriptions.Item>
          <Descriptions.Item label="吞吐量">
            {formatValue(caseItem.request_throughput, ' req/s')}
          </Descriptions.Item>
          <Descriptions.Item label="Avg">
            {formatValue(caseItem.avg_latency, ' s')}
          </Descriptions.Item>
          <Descriptions.Item label="P50">
            {formatValue(caseItem.p50_latency, ' s')}
          </Descriptions.Item>
          <Descriptions.Item label="P90">
            {formatValue(caseItem.p90_latency, ' s')}
          </Descriptions.Item>
          <Descriptions.Item label="P99">
            {formatValue(caseItem.p99_latency, ' s')}
          </Descriptions.Item>
          <Descriptions.Item label="成功率">
            {formatValue(caseItem.success_rate * 100, '%')}
          </Descriptions.Item>
          <Descriptions.Item label="状态">
            <Tag color={caseItem.status === 'success' ? 'green' : 'red'}>
              {caseItem.status}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="标签">
            {caseItem.tags.length > 0 ? caseItem.tags.join(', ') : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="vLLM 参数">
            {Object.entries(caseItem.compare?.server_args ?? {}).length > 0
              ? Object.entries(caseItem.compare?.server_args ?? {})
                  .map(([key, value]) => `--${key}=${value}`)
                  .join(', ')
              : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="Run">
            {caseItem.run_ids[0] ? (
              <Button type="link" onClick={() => onOpenRun(caseItem.run_ids[0])}>
                {caseItem.run_ids[0]}
              </Button>
            ) : (
              '-'
            )}
          </Descriptions.Item>
        </Descriptions>
      </Space>
    </Card>
  )
}
