import { Card, Col, Row, Statistic, Tag, Typography } from 'antd'
import type { CaseSummary } from '../../types/dashboard'

const { Paragraph, Text } = Typography

interface RecommendationCardsProps {
  highestRiskCase: CaseSummary | null
  onOpenRun: (runId: string) => void
  recommendedCase: CaseSummary | null
}

function renderTags(tags: string[]) {
  return tags.slice(0, 4).map((tag) => (
    <Tag key={tag} color={tag.includes('risk') || tag.includes('failed') ? 'red' : 'blue'}>
      {tag}
    </Tag>
  ))
}

export function RecommendationCards({
  highestRiskCase,
  onOpenRun,
  recommendedCase,
}: RecommendationCardsProps) {
  return (
    <Row gutter={[16, 16]}>
      <Col span={12}>
        <Card
          className="dashboard-panel"
          title="当前推荐配置"
          extra={
            recommendedCase?.run_ids[0] ? (
              <a onClick={() => onOpenRun(recommendedCase.run_ids[0])}>查看 Run</a>
            ) : null
          }
        >
          {recommendedCase ? (
            <>
              <Text strong>{recommendedCase.serve_name}</Text>
              <Paragraph type="secondary">
                {recommendedCase.dataset_name} / {recommendedCase.plan_name}
              </Paragraph>
              <Statistic
                precision={2}
                suffix="req/s"
                title="请求吞吐"
                value={recommendedCase.request_throughput ?? 0}
              />
              <div className="dashboard-tag-row">{renderTags(recommendedCase.tags)}</div>
            </>
          ) : (
            <Text type="secondary">暂无可推荐的成功 case。</Text>
          )}
        </Card>
      </Col>
      <Col span={12}>
        <Card className="dashboard-panel" title="当前最高风险配置">
          {highestRiskCase ? (
            <>
              <Text strong>{highestRiskCase.serve_name}</Text>
              <Paragraph type="secondary">
                {highestRiskCase.dataset_name} / {highestRiskCase.plan_name}
              </Paragraph>
              <Statistic
                title="失败原因"
                value={highestRiskCase.failure_reason ?? highestRiskCase.status}
              />
              <div className="dashboard-tag-row">{renderTags(highestRiskCase.tags)}</div>
            </>
          ) : (
            <Text type="secondary">暂无风险 case。</Text>
          )}
        </Card>
      </Col>
    </Row>
  )
}
