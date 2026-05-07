import { Button, Card, Col, Progress, Row, Space, Table, Tag, Typography } from 'antd'
import { RecommendationCards } from '../components/overview/RecommendationCards'
import type { CaseSummary, DashboardSnapshot } from '../types/dashboard'

const { Paragraph, Text, Title } = Typography

interface OverviewPageProps {
  onOpenMatrix: (matrixId: string) => void
  onOpenRun: (runId: string) => void
  snapshot: DashboardSnapshot
}

function rankCases(cases: CaseSummary[]): CaseSummary[] {
  return [...cases]
    .filter((caseItem) => caseItem.status === 'success')
    .sort(
      (left, right) =>
        (right.request_throughput ?? 0) - (left.request_throughput ?? 0) ||
        (left.p99_latency ?? Number.POSITIVE_INFINITY) -
          (right.p99_latency ?? Number.POSITIVE_INFINITY),
    )
}

export function OverviewPage({
  onOpenMatrix,
  onOpenRun,
  snapshot,
}: OverviewPageProps) {
  const recommendedCase =
    snapshot.cases.find((caseItem) => caseItem.case_id === snapshot.overview.recommended_case_id) ??
    null
  const highestRiskCase =
    snapshot.cases.find((caseItem) => caseItem.case_id === snapshot.overview.highest_risk_case_id) ??
    null
  const topCases = rankCases(snapshot.cases).slice(0, 5)
  const failureCases = snapshot.cases.filter((caseItem) => caseItem.status !== 'success')

  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Card className="dashboard-hero" variant="borderless">
        <Text className="dashboard-eyebrow">一屏结论</Text>
        <Title level={2}>先看结论，再看证据</Title>
        <Paragraph>
          当前快照覆盖 {snapshot.meta.matrix_count} 个矩阵批次、{snapshot.meta.run_count} 个
          成功 run。首页默认给出推荐配置和高风险配置，点进去再看矩阵与单次 run 细节。
        </Paragraph>
        {snapshot.matrices[0] ? (
          <Button type="link" onClick={() => onOpenMatrix(snapshot.matrices[0].matrix_id)}>
            进入最新矩阵
          </Button>
        ) : null}
      </Card>

      <RecommendationCards
        highestRiskCase={highestRiskCase}
        onOpenRun={onOpenRun}
        recommendedCase={recommendedCase}
      />

      <Row gutter={[16, 16]}>
        <Col span={16}>
          <Card className="dashboard-panel" title="Top 配置榜">
            <Table
              dataSource={topCases}
              pagination={false}
              rowKey="case_id"
              columns={[
                {
                  title: '配置',
                  dataIndex: 'serve_name',
                  key: 'serve_name',
                  render: (value: string, record: CaseSummary) => (
                    <Button
                      type="link"
                      onClick={() => record.run_ids[0] && onOpenRun(record.run_ids[0])}
                    >
                      {value}
                    </Button>
                  ),
                },
                { title: 'Dataset', dataIndex: 'dataset_name', key: 'dataset_name' },
                { title: 'Plan', dataIndex: 'plan_name', key: 'plan_name' },
                {
                  title: '吞吐',
                  key: 'request_throughput',
                  render: (_, record: CaseSummary) =>
                    record.request_throughput?.toFixed(2) ?? '-',
                },
                {
                  title: 'P99',
                  key: 'p99_latency',
                  render: (_, record: CaseSummary) => record.p99_latency?.toFixed(2) ?? '-',
                },
                {
                  title: '标签',
                  key: 'tags',
                  render: (_, record: CaseSummary) => (
                    <>
                      {record.tags.slice(0, 3).map((tag) => (
                        <Tag key={tag}>{tag}</Tag>
                      ))}
                    </>
                  ),
                },
              ]}
            />
          </Card>
        </Col>
        <Col span={8}>
          <Card className="dashboard-panel" title="失败风险榜">
            <Space orientation="vertical" style={{ width: '100%' }}>
              {failureCases.slice(0, 5).map((item) => (
                <div key={item.case_id} className="dashboard-list-item">
                  <Text strong>{item.serve_name}</Text>
                  <Paragraph type="secondary" style={{ marginBottom: 0 }}>
                    {item.failure_reason ?? 'unknown'}
                  </Paragraph>
                </div>
              ))}
            </Space>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col span={12}>
          <Card className="dashboard-panel" title="实验覆盖范围">
            <Space orientation="vertical" style={{ width: '100%' }}>
              {snapshot.matrices.map((item) => (
                <div key={item.matrix_id} className="dashboard-list-item">
                  <Text strong>{item.matrix_id}</Text>
                  <Paragraph type="secondary" style={{ marginBottom: 8 }}>
                    {item.total_cases ?? 0} case / {item.success_cases ?? 0} 成功
                  </Paragraph>
                  <Button type="link" onClick={() => onOpenMatrix(item.matrix_id)}>
                    查看矩阵
                  </Button>
                </div>
              ))}
            </Space>
          </Card>
        </Col>
        <Col span={12}>
          <Card className="dashboard-panel" title="稳定性摘要">
            <Space orientation="vertical" style={{ width: '100%' }}>
              <div>
                <Text>成功 case 占比</Text>
                <Progress
                  percent={
                    snapshot.cases.length === 0
                      ? 0
                      : Math.round(
                          (snapshot.cases.filter((item) => item.status === 'success').length /
                            snapshot.cases.length) *
                            100,
                        )
                  }
                  strokeColor="#1a7f55"
                />
              </div>
              <div>
                <Text>失败 case 占比</Text>
                <Progress
                  percent={
                    snapshot.cases.length === 0
                      ? 0
                      : Math.round(
                          (snapshot.cases.filter((item) => item.status !== 'success').length /
                            snapshot.cases.length) *
                            100,
                        )
                  }
                  status="exception"
                />
              </div>
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  )
}
