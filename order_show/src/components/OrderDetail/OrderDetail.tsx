import React, { useState, useEffect } from 'react';
import {
  Message,
  OrderAttr,
  OrderMessagesResponse,
} from '../../types';
import {
  getOrderMessages,
  getOrderAttrs,
  getOrderSummary,
} from '../../api/order';
import {
  filterNonEasyMessages,
  filterEasyMessages,
} from '../../utils';
import MessageList from './MessageList';
import MetricsPanel from './MetricsPanel';

interface OrderDetailProps {
  orderId: string;
}

const OrderDetail: React.FC<OrderDetailProps> = ({ orderId }) => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [orderMessages, setOrderMessages] = useState<OrderMessagesResponse | null>(null);
  const [orderAttr, setOrderAttr] = useState<OrderAttr | null>(null);
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);

  // 展开状态
  const [showOrderAttr, setShowOrderAttr] = useState(false);
  const [showMscDict, setShowMscDict] = useState(false);
  const [showMscPrompt, setShowMscPrompt] = useState(false);
  const [showSummary, setShowSummary] = useState(false);
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({});

  // 获取订单数据
  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      setError(null);

      try {
        // 获取消息
        const messagesResp = await getOrderMessages(orderId);
        setOrderMessages(messagesResp);

        // 获取属性
        const attrResp = await getOrderAttrs(orderId);
        setOrderAttr(attrResp);

        // 获取摘要
        try {
          const summaryResp = await getOrderSummary(orderId);
          setSummary(summaryResp);
        } catch {
          // summary可能不存在
          setSummary(null);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : '获取数据失败');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [orderId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="card-muted text-center py-8">
        <p className="text-red-500">{error}</p>
      </div>
    );
  }

  if (!orderMessages || !orderAttr) {
    return (
      <div className="card-muted text-center py-8">
        <p className="text-gray-500 dark:text-slate-400">订单不存在</p>
      </div>
    );
  }

  // 检查是否是最后一个订单
  const notLastOrder =
    !orderMessages.is_last_order && orderMessages.order_ids.length > 1;

  // 过滤消息
  const orderMsgs = filterNonEasyMessages(orderMessages.result);
  const easyMsgs = filterEasyMessages(orderMessages.result);

  if (orderMsgs.length === 0) {
    return (
      <div className="card-muted text-center py-8">
        <p className="text-gray-500 dark:text-slate-400">订单没有任何订单消息</p>
      </div>
    );
  }

  // 构建外部消息（时间线、购买记录等）
  const { externalOrderMsg, externalEasyMsg } = buildExternalMessages(
    orderAttr,
    orderMsgs
  );

  // 构建句子标签（创建新对象避免修改原始数据）
  const sentence2label = { ...(orderAttr.sentence2label || {}) };

  // 构建消息序号映射
  const message2index: Record<string, number> = {};
  orderMsgs.forEach((msg, idx) => {
    message2index[msg.text] = idx;
  });

  // 添加text_events标签（不包括序号）
  Object.entries(orderAttr.text_events || {}).forEach(([text, modelId]) => {
    if (sentence2label[text]) {
      sentence2label[text] += `, [${modelId}]`;
    } else {
      sentence2label[text] = `[${modelId}]`;
    }
  });

  // AI easy消息的角色标签
  const aiEasy2tags: Record<string, string> = {};
  orderMessages.result
    .filter((msg) => msg.is_easy && msg.role)
    .forEach((msg) => {
      if (msg.role) {
        aiEasy2tags[msg.text] = msg.role;
      }
    });

  return (
    <div className="space-y-6">
      {/* 非最后一个订单警告 */}
      {notLastOrder && (
        <div className="rounded-lg bg-amber-50 p-4 border-2 border-amber-300 dark:bg-amber-900/30 dark:border-amber-500/60">
          <p className="text-amber-900 font-semibold tracking-tight dark:text-amber-100">
            这不是用户的最后一个订单!
          </p>
          <details className="mt-2 text-amber-800 dark:text-amber-100">
            <summary className="cursor-pointer hover:underline text-sm uppercase tracking-wide">
              查看用户的其他订单
            </summary>
            <pre className="mt-2 text-sm whitespace-pre-wrap">
              {JSON.stringify(orderMessages.order_ids, null, 2)}
            </pre>
          </details>
        </div>
      )}

      {/* 左右分屏布局 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* 左侧：消息区域 */}
        <div className="space-y-6">
          <MessageList
            title="订单消息"
            messages={orderMsgs}
            externalMessages={externalOrderMsg}
            text2note={sentence2label}
            message2index={message2index}
            bgColor="bg-white"
            titleColor="bg-primary"
          />

          {easyMsgs.length > 0 && (
            <MessageList
              title="私信消息"
              messages={easyMsgs}
              externalMessages={externalEasyMsg}
              text2note={aiEasy2tags}
              bgColor="bg-white"
              titleColor="bg-secondary"
            />
          )}
        </div>

        {/* 右侧：属性区域 */}
        <div className="space-y-6">
          <MetricsPanel attr={orderAttr} orderId={orderId} />

          {/* 展开区域 */}
          <div className="card-muted space-y-3" translate="no">
            <ExpandableSection
              title="订单属性"
              expanded={showOrderAttr}
              onToggle={() => setShowOrderAttr(!showOrderAttr)}
            >
              <pre className="text-sm text-foreground whitespace-pre-wrap overflow-auto">
                {JSON.stringify(orderAttr, null, 2)}
              </pre>
            </ExpandableSection>

            <ExpandableSection
              title="消息字典"
              expanded={showMscDict}
              onToggle={() => setShowMscDict(!showMscDict)}
            >
              <pre className="text-sm text-foreground whitespace-pre-wrap overflow-auto">
                {JSON.stringify(orderMessages.result, null, 2)}
              </pre>
            </ExpandableSection>

            <ExpandableSection
              title="消息提示"
              expanded={showMscPrompt}
              onToggle={() => setShowMscPrompt(!showMscPrompt)}
            >
              <pre className="text-sm text-foreground whitespace-pre-wrap">
                {buildMscPrompt(orderMessages.result)}
              </pre>
            </ExpandableSection>

            {summary ? (
              <ExpandableSection
                title="订单总结(summary)"
                expanded={showSummary}
                onToggle={() => setShowSummary(!showSummary)}
              >
                <div className="space-y-4">
                  <div>
                    <h5 className="font-medium text-foreground mb-2">Problem</h5>
                    <p className="text-foreground">
                      {(summary.user_profile as { problem?: string })?.problem || '-'}
                    </p>
                  </div>
                  <div>
                    <h5 className="font-medium text-foreground mb-2">完整 Summary</h5>
                    <pre className="text-sm text-foreground whitespace-pre-wrap overflow-auto">
                      {JSON.stringify(summary, null, 2)}
                    </pre>
                  </div>
                </div>
              </ExpandableSection>
            ) : null}

            {/* 特殊条件展开区域 */}
            <SpecialExpandSections attr={orderAttr} filterSql="" />
          </div>
        </div>
      </div>
    </div>
  );
};

// 构建外部消息
function buildExternalMessages(
  attr: OrderAttr,
  orderMsgs: Message[]
): { externalOrderMsg: { text: string; ts_ms: number }[]; externalEasyMsg: { text: string; ts_ms: number }[] } {
  const externalOrderMsg: { text: string; ts_ms: number }[] = [];
  const externalEasyMsg: { text: string; ts_ms: number }[] = [];

  const timeLines = (attr.timelines || []).filter((i) => i.ts_ms).sort(
    (a, b) => a.ts_ms - b.ts_ms
  );

  const lastMsgTs = orderMsgs.length > 0 ? orderMsgs[orderMsgs.length - 1].ts_ms : 0;
  const lastTimelineTs = timeLines.length > 0 ? timeLines[timeLines.length - 1].ts_ms : 0;
  const threshold = Math.max(lastMsgTs, lastTimelineTs);

  // 辅助函数：检查时间区间内是否有用户消息
  const appearMsgInTimeInterval = (timeBegin: number, timeEnd: number): boolean => {
    for (const msg of orderMsgs) {
      if (msg.ts_ms >= timeBegin && msg.ts_ms <= timeEnd) {
        return true;
      }
    }
    return false;
  };

  // 处理购买记录 - 带合并逻辑
  (attr.purchase_record || []).forEach((record, idx) => {
    let msgStr = idx === 0 ? '首次充值(消息可能截止到这里)' : '充值';
    if ((record.is_refund || 0) !== 0) {
      msgStr += ' [已退款]';
    }

    const targetList = record.created_at <= threshold ? externalOrderMsg : externalEasyMsg;
    const eventTsMs = record.created_at;
    const timeEnd = eventTsMs;
    const timeBegin = targetList.length > 0 ? targetList[targetList.length - 1].ts_ms : eventTsMs;

    if (targetList.length === 0) {
      // 第一条记录，直接添加
      targetList.push({ text: msgStr, ts_ms: eventTsMs });
    } else {
      // 尝试合并
      const lastMsg = targetList[targetList.length - 1];
      const lastMsgBase = lastMsg.text.split(' X')[0]; // 提取基础消息（去掉 X N 部分）
      const currentMsgBase = msgStr.split(' X')[0];

      // 如果：
      // 1. 消息类型相同（都是充值或都是首次充值）
      // 2. 时间区间内没有用户消息
      // 则合并
      if (lastMsgBase === currentMsgBase && !appearMsgInTimeInterval(timeBegin, timeEnd)) {
        // 提取已有的计数
        let count = 1;
        const match = lastMsg.text.match(/ X (\d+)$/);
        if (match) {
          count = parseInt(match[1], 10);
        }
        // 更新为合并后的消息
        targetList[targetList.length - 1].text = `${lastMsgBase} X ${count + 1}`;
      } else {
        // 不合并，添加新记录
        targetList.push({ text: msgStr, ts_ms: eventTsMs });
      }
    }
  });

  // 处理时间线
  timeLines.forEach((timeline) => {
    if (timeline.ts_ms) {
      externalOrderMsg.push({ text: timeline.text, ts_ms: timeline.ts_ms });
    }
  });

  // 订单达到3分钟
  if (orderMsgs.length > 0 && orderMsgs[orderMsgs.length - 1].ts_ms - orderMsgs[0].ts_ms > 1000 * 60 * 3) {
    externalOrderMsg.push({
      text: '订单达到3分钟',
      ts_ms: orderMsgs[0].ts_ms + 1000 * 60 * 3,
    });
  }

  // 按时间排序
  externalOrderMsg.sort((a, b) => a.ts_ms - b.ts_ms);
  externalEasyMsg.sort((a, b) => a.ts_ms - b.ts_ms);

  return { externalOrderMsg, externalEasyMsg };
}

// 可展开区域组件
interface ExpandableSectionProps {
  title: string;
  expanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}

const ExpandableSection: React.FC<ExpandableSectionProps> = ({
  title,
  expanded,
  onToggle,
  children,
}) => (
  <details open={expanded} className="group border-2 border-transparent rounded-lg bg-white px-4 py-3 transition-all duration-200 hover:border-primary dark:bg-slate-900 dark:hover:border-blue-400/70 dark:border-slate-800">
    <summary
      onClick={(e) => {
        e.preventDefault();
        onToggle();
      }}
      className="cursor-pointer font-semibold text-primary uppercase tracking-wide list-none flex items-center justify-between"
    >
      <span>{title}</span>
      <span className="transform group-open:rotate-90 transition-transform text-sm">
        ▶
      </span>
    </summary>
    <div className="mt-3 bg-muted rounded-lg p-4 dark:bg-slate-900">{children}</div>
  </details>
);

// 特殊展开区域（根据条件显示）
interface SpecialExpandSectionsProps {
  attr: OrderAttr;
  filterSql: string;
}

const SpecialExpandSections: React.FC<SpecialExpandSectionsProps> = ({
  attr,
  filterSql,
}) => {
  const sections: { title: string; expanded: boolean; content: React.ReactNode }[] = [];

  if (filterSql.includes('ruq_score') && attr.ruq_think) {
    sections.push({
      title: 'pi reply_user_question think',
      expanded: true,
      content: <div>{JSON.stringify(attr.ruq_think, null, 2)}</div>,
    });
  }

  if (filterSql.includes('before_reading_score') && attr.before_reading_think) {
    sections.push({
      title: 'before_reading_think',
      expanded: true,
      content: <div>{JSON.stringify(attr.before_reading_think, null, 2)}</div>,
    });
  }

  if (filterSql.includes('ruq_v2') && (attr.ruq_v2_raw || attr.ruq_v2_think)) {
    sections.push({
      title: 'ruq_v2_results',
      expanded: true,
      content: (
        <div className="space-y-3">
          <div>{JSON.stringify(attr.ruq_v2_raw, null, 2)}</div>
          <div>{JSON.stringify(attr.ruq_v2_think, null, 2)}</div>
        </div>
      ),
    });
  }

  if (sections.length === 0) return null;

  return (
    <>
      {sections.map((section) => (
        <ExpandableSection
          key={section.title}
          title={section.title}
          expanded={section.expanded}
          onToggle={() => {}}
        >
          {section.content}
        </ExpandableSection>
      ))}
    </>
  );
};

// 构建消息提示
function buildMscPrompt(messages: Message[]): string {
  const roleMap: Record<string, string> = {
    true: 'User',
    false: 'Assistant',
  };

  return messages
    .map((msg) => {
      const role = roleMap[String(msg.from_user)] || 'Unknown';
      const content = msg.text.replace(/"/g, '\\"');
      return `${role}: "${content}"`;
    })
    .join('\n');
}

export default OrderDetail;
