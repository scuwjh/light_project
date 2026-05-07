import { Card, Descriptions, Tag } from 'antd'
import type { RunSummary } from '../../types/dashboard'

interface RunSummaryPanelProps {
  run: RunSummary
}

export function RunSummaryPanel({ run }: RunSummaryPanelProps) {
  const argsText = JSON.stringify(run.server_config, null, 2)

  return (
    <Card className="dashboard-panel" title={`Run ${run.run_id}`}>
      <Descriptions bordered column={2} size="small">
        <Descriptions.Item label="Serve">{run.serve_name}</Descriptions.Item>
        <Descriptions.Item label="Dataset">{run.dataset_name}</Descriptions.Item>
        <Descriptions.Item label="Plan">{run.plan_name}</Descriptions.Item>
        <Descriptions.Item label="Parallel">{run.parallel_mode}</Descriptions.Item>
        <Descriptions.Item label="Quant">{run.quant_scheme}</Descriptions.Item>
        <Descriptions.Item label="Success Rate">
          {(run.success_rate * 100).toFixed(2)}%
        </Descriptions.Item>
        <Descriptions.Item label="Throughput">
          {run.request_throughput?.toFixed(2) ?? '-'}
        </Descriptions.Item>
        <Descriptions.Item label="P99 Latency">
          {run.p99_latency?.toFixed(2) ?? '-'}
        </Descriptions.Item>
      </Descriptions>
      <div className="dashboard-tag-row">
        {run.tags.map((tag) => (
          <Tag key={tag}>{tag}</Tag>
        ))}
      </div>
      <pre className="run-args-block">{argsText}</pre>
    </Card>
  )
}
