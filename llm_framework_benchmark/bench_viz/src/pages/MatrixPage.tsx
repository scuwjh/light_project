import { Button, Card, Descriptions, Empty, Select, Segmented, Space, Spin, Typography } from 'antd'
import { useMemo, useState } from 'react'
import { CaseHeatmap, type MatrixMetricKey } from '../components/matrix/CaseHeatmap'
import type { CaseSummary, DashboardSnapshot, MatrixDetailResponse } from '../types/dashboard'

const { Paragraph, Text, Title } = Typography

interface MatrixPageProps {
  loading: boolean
  matrixDetail: MatrixDetailResponse | null
  onOpenRun: (runId: string) => void
  onSelectMatrix: (matrixId: string) => void
  snapshot: DashboardSnapshot
}

export function MatrixPage({
  loading,
  matrixDetail,
  onOpenRun,
  onSelectMatrix,
  snapshot,
}: MatrixPageProps) {
  const [metricKey, setMetricKey] = useState<MatrixMetricKey>('request_throughput')
  const [selectedDataset, setSelectedDataset] = useState<string | null>(null)

  const matrix = matrixDetail?.matrix ?? null
  const availableDatasetNames = matrix?.dataset_names ?? []
  const activeDataset =
    selectedDataset && availableDatasetNames.includes(selectedDataset)
      ? selectedDataset
      : availableDatasetNames[0] ?? null

  const visibleCases = useMemo(() => {
    if (!matrixDetail || !activeDataset) {
      return []
    }
    return matrixDetail.cases.filter((caseItem) => caseItem.dataset_name === activeDataset)
  }, [activeDataset, matrixDetail])

  const [selectedCase, setSelectedCase] = useState<CaseSummary | null>(null)

  if (loading) {
    return (
      <div className="dashboard-empty">
        <Spin size="large" />
      </div>
    )
  }

  if (!matrixDetail || !matrix) {
    return <Empty description="未加载到矩阵详情" />
  }

  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Card className="dashboard-panel">
        <Space align="center" className="matrix-toolbar">
          <div>
            <Text className="dashboard-eyebrow">交叉实验矩阵</Text>
            <Title level={3}>{matrix.matrix_id}</Title>
            <Paragraph type="secondary">
              选一个 dataset，再切指标看每个 `serve x plan` 组合的表现。
            </Paragraph>
          </div>
          <Select
            options={snapshot.matrices.map((item) => ({
              value: item.matrix_id,
              label: item.matrix_id,
            }))}
            style={{ minWidth: 240 }}
            value={matrix.matrix_id}
            onChange={onSelectMatrix}
          />
          <Select
            options={availableDatasetNames.map((item) => ({ value: item, label: item }))}
            style={{ minWidth: 220 }}
            value={activeDataset ?? undefined}
            onChange={setSelectedDataset}
          />
          <Segmented
            options={[
              { label: '吞吐', value: 'request_throughput' },
              { label: 'P99', value: 'p99_latency' },
              { label: '成功率', value: 'success_rate' },
            ]}
            value={metricKey}
            onChange={(value) => setMetricKey(value as MatrixMetricKey)}
          />
        </Space>
      </Card>

      <Card className="dashboard-panel" title="矩阵热力图">
        <CaseHeatmap
          cases={visibleCases}
          metricKey={metricKey}
          onSelectCase={setSelectedCase}
          planNames={matrix.plan_names}
          serveNames={[...new Set(visibleCases.map((item) => item.serve_name))]}
        />
      </Card>

      <Card className="dashboard-panel" title="Case 侧栏">
        {selectedCase ? (
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="Serve">{selectedCase.serve_name}</Descriptions.Item>
            <Descriptions.Item label="Plan">{selectedCase.plan_name}</Descriptions.Item>
            <Descriptions.Item label="Dataset">{selectedCase.dataset_name}</Descriptions.Item>
            <Descriptions.Item label="Status">{selectedCase.status}</Descriptions.Item>
            <Descriptions.Item label="Throughput">
              {selectedCase.request_throughput?.toFixed(2) ?? '-'}
            </Descriptions.Item>
            <Descriptions.Item label="P99">
              {selectedCase.p99_latency?.toFixed(2) ?? '-'}
            </Descriptions.Item>
            <Descriptions.Item label="Success Rate">
              {(selectedCase.success_rate * 100).toFixed(2)}%
            </Descriptions.Item>
            <Descriptions.Item label="Tags">
              {selectedCase.tags.join(', ') || '-'}
            </Descriptions.Item>
            <Descriptions.Item label="Failure">
              {selectedCase.failure_reason ?? '-'}
            </Descriptions.Item>
            <Descriptions.Item label="Run">
              {selectedCase.run_ids[0] ? (
                <Button
                  type="link"
                  size="small"
                  onClick={() => onOpenRun(selectedCase.run_ids[0])}
                >
                  {selectedCase.run_ids[0]}
                </Button>
              ) : (
                '-'
              )}
            </Descriptions.Item>
          </Descriptions>
        ) : (
          <Empty description="点击热力图中的某个格子查看 case 详情" />
        )}
      </Card>
    </Space>
  )
}
