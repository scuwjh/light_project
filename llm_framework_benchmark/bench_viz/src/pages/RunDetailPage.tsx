import { Alert, Button, Card, Empty, Space, Statistic, Table } from 'antd'
import { RunSummaryPanel } from '../components/run/RunSummaryPanel'
import type { RunDetailResponse } from '../types/dashboard'

interface RunDetailPageProps {
  loading: boolean
  onBackToMatrix: () => void
  runDetail: RunDetailResponse | null
}

export function RunDetailPage({
  loading,
  onBackToMatrix,
  runDetail,
}: RunDetailPageProps) {
  if (loading) {
    return <Card loading className="dashboard-panel" />
  }

  if (!runDetail) {
    return <Empty description="未加载到 run 详情" />
  }

  const run = runDetail.run
  const gpuOverall = run.gpu_summary?.overall ?? {}
  const artifactEntries = Object.entries(run.output_files)

  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Button onClick={onBackToMatrix}>返回矩阵</Button>
      <RunSummaryPanel run={run} />

      <Card className="dashboard-panel" title="关键指标">
        <Space size={32} wrap>
          <Statistic title="请求数" value={run.request_count ?? 0} />
          <Statistic title="成功数" value={run.success_count ?? 0} />
          <Statistic title="失败数" value={run.failure_count ?? 0} />
          <Statistic title="P99 延迟" value={run.p99_latency ?? 0} precision={2} />
          <Statistic
            title="请求吞吐"
            value={run.request_throughput ?? 0}
            precision={2}
          />
          <Statistic
            title="GPU 平均利用率"
            value={Number(gpuOverall.avg_gpu_utilization ?? 0)}
            precision={2}
          />
        </Space>
      </Card>

      <Card className="dashboard-panel" title="Artifact 路径">
        <Table
          dataSource={artifactEntries.map(([key, value]) => ({ key, value }))}
          pagination={false}
          columns={[
            { title: '名称', dataIndex: 'key', key: 'key' },
            { title: '路径', dataIndex: 'value', key: 'value' },
          ]}
          rowKey="key"
        />
      </Card>

      {run.failure_count && run.failure_count > 0 ? (
        <Alert
          showIcon
          type="warning"
          title="这个 run 存在失败请求"
          description="建议结合 errors.jsonl 和 server log 继续排查。"
        />
      ) : null}
    </Space>
  )
}
