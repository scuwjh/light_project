import React, { useState } from 'react';
import { Copy, Check } from 'lucide-react';
import { OrderAttr, GptEvalScoreDetail } from '../../types';
import { copyTextToClipboard, getValueByDictPath, parseGptEval } from '../../utils';

interface MetricsPanelProps {
  attr: OrderAttr;
  orderId?: string;
}

const METRIC_KEYS = [
  'ai',
  'product',
  'ticktime',
  'total_cost',
  'ord_type',
  'order_price',
  'gpt_score',
  'country',
  'channel',
];

const LOG_GPT_MAP: Record<string, string> = {
  'psy-l3.1-8b.full.dpo.v6.3.b.08.e1': '371',
  'psy-l3.1-8b.full.dpo.b.05.v5.3.llama8b.ft255.0224.lr2.e2.W8A8-Dynamic-Per-Token': '278',
  'psy-l3.1-8b.full.dpo.v8.3.m411.e1': '422',
};

const MetricsPanel: React.FC<MetricsPanelProps> = ({ attr, orderId }) => {
  const [copied, setCopied] = useState(false);
  const gptEval = parseGptEval(attr.gpt_eval);
  const gptDetail = gptEval.gpt_detail;
  const scoreInfo = gptDetail?.score;
  const scoringDetails: GptEvalScoreDetail[] = Array.isArray(scoreInfo?.scoring_details)
    ? (scoreInfo?.scoring_details as GptEvalScoreDetail[])
    : [];
  const redFlags = Array.isArray(gptDetail?.red_flags_analysis)
    ? gptDetail?.red_flags_analysis
    : [];
  const gptScoreValue =
    typeof attr.gpt_score === 'number' || typeof attr.gpt_score === 'string'
      ? attr.gpt_score
      : gptEval.gpt_score;
  const hasRawGptEval = Boolean(attr.gpt_eval);
  const hasGptEval =
    (gptScoreValue !== undefined && gptScoreValue !== null) ||
    hasRawGptEval ||
    typeof scoreInfo?.base_score === 'number' ||
    typeof scoreInfo?.final_score === 'number' ||
    scoringDetails.length > 0 ||
    typeof gptDetail?.is_valid_order === 'boolean' ||
    typeof gptDetail?.red_flag_detected === 'boolean' ||
    Boolean(gptDetail?.validity_analysis) ||
    redFlags.length > 0;

  // 复制订单ID
  const handleCopyOrderId = async () => {
    if (!orderId) return;
    try {
      const success = await copyTextToClipboard(orderId);
      if (!success) return;
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  // 提取指标数据
  const metrics = METRIC_KEYS.map((key) => {
    let value = getValueByDictPath(attr as unknown as Record<string, unknown>, key);

    // 特殊处理
    if (key === 'total_cost' && typeof value === 'number') {
      value = Math.round(value * 10) / 10;
    }
    if (key === 'gpt_score' && gptScoreValue !== undefined && gptScoreValue !== null) {
      value = gptScoreValue;
    }
    if (key === 'log.gpt' && typeof value === 'string') {
      value = LOG_GPT_MAP[value] || value;
    }

    return { key, value };
  });

  return (
    <div className="space-y-6">
      <div className="space-y-6" translate="no">
        {/* 订单ID */}
        {orderId && (
          <div className="bg-foreground text-white px-4 py-3 rounded-lg flex items-center justify-between gap-3 dark:bg-slate-800 dark:text-slate-100">
            <div className="flex-1 min-w-0">
              <div className="text-[10px] uppercase tracking-wider text-white/60 mb-1 dark:text-slate-300/70">Order ID</div>
              <div className="text-sm font-semibold break-all">{orderId}</div>
            </div>
            <button
              onClick={handleCopyOrderId}
              className="flex-shrink-0 p-2 hover:bg-white/10 rounded transition-colors dark:hover:bg-slate-700"
              title="复制订单ID"
            >
              {copied ? (
                <Check className="w-4 h-4 text-green-400" />
              ) : (
                <Copy className="w-4 h-4 text-white/80" />
              )}
            </button>
          </div>
        )}

        {/* 核心指标 */}
        <div className="card-muted">
          <h4 className="text-lg font-semibold text-foreground mb-4 dark:text-slate-100">
            订单指标
          </h4>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            {metrics.map(({ key, value }) => (
              <div
                key={key}
                className="bg-white rounded-lg p-4 border-2 border-transparent hover:border-primary transition-all dark:bg-slate-900 dark:border-slate-800 dark:hover:border-blue-400/70"
              >
                <div className="text-xs text-gray-500 uppercase tracking-wide dark:text-slate-400">
                  {key}
                </div>
                <div className="text-lg font-semibold text-foreground mt-1 break-all dark:text-slate-100">
                  {value?.toString() || '-'}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* AB测试 */}
        {attr.ab_test && Object.keys(attr.ab_test).length > 0 && (
          <div className="card-muted">
            <h4 className="text-lg font-semibold text-foreground mb-4 dark:text-slate-100">
              AB Test
            </h4>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
              {Object.entries(attr.ab_test).map(([key, value]) => (
                <div
                  key={key}
                  className="bg-white rounded-lg p-4 border-2 border-transparent hover:border-secondary transition-all dark:bg-slate-900 dark:border-slate-800 dark:hover:border-emerald-400/60"
                >
                  <div className="text-xs text-gray-500 uppercase tracking-wide dark:text-slate-400">
                    {key}
                  </div>
                  <div className="text-lg font-semibold text-foreground mt-1 break-all dark:text-slate-100">
                    {value?.toString() || '-'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* GPT打分 */}
      {hasGptEval && (
        <div className="card-muted" translate="yes">
          <h4 className="text-lg font-semibold text-foreground mb-4 dark:text-slate-100">
            GPT打分
          </h4>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            {[
              { key: 'gpt_score', value: gptScoreValue },
              { key: 'base_score', value: scoreInfo?.base_score },
              { key: 'final_score', value: scoreInfo?.final_score },
              {
                key: 'is_valid_order',
                value:
                  typeof gptDetail?.is_valid_order === 'boolean'
                    ? gptDetail.is_valid_order
                    : undefined,
              },
              {
                key: 'red_flag_detected',
                value:
                  typeof gptDetail?.red_flag_detected === 'boolean'
                    ? gptDetail.red_flag_detected
                    : undefined,
              },
            ]
              .filter((item) => item.value !== undefined && item.value !== null)
              .map((item) => (
                <div
                  key={item.key}
                  className="bg-white rounded-lg p-4 border-2 border-transparent hover:border-primary transition-all dark:bg-slate-900 dark:border-slate-800 dark:hover:border-blue-400/70"
                >
                  <div className="text-xs text-gray-500 uppercase tracking-wide dark:text-slate-400">
                    {item.key}
                  </div>
                  <div className="text-lg font-semibold text-foreground mt-1 break-all dark:text-slate-100">
                    {item.value?.toString() || '-'}
                  </div>
                </div>
              ))}
          </div>

          {gptDetail?.validity_analysis && (
            <div className="mt-4 bg-white rounded-lg p-4 border-2 border-transparent dark:bg-slate-900 dark:border-slate-800">
              <div className="text-xs text-gray-500 uppercase tracking-wide dark:text-slate-400">
                validity_analysis
              </div>
              <p className="text-sm text-foreground mt-2 whitespace-pre-wrap dark:text-slate-100">
                {gptDetail.validity_analysis}
              </p>
            </div>
          )}

          {redFlags.length > 0 && (
            <div className="mt-4 bg-white rounded-lg p-4 border-2 border-transparent dark:bg-slate-900 dark:border-slate-800">
              <div className="text-xs text-gray-500 uppercase tracking-wide dark:text-slate-400">
                red_flags_analysis
              </div>
              <pre className="text-sm text-foreground mt-2 whitespace-pre-wrap dark:text-slate-100">
                {JSON.stringify(redFlags, null, 2)}
              </pre>
            </div>
          )}

          {scoringDetails.length > 0 && (
            <div className="mt-4">
              <div className="text-sm font-semibold text-foreground mb-3 dark:text-slate-100">
                评分细项
              </div>
              <div className="space-y-3">
                {scoringDetails.map((detail, idx) => (
                  <div
                    key={`${detail.type || 'score'}-${idx}`}
                    className="bg-white rounded-lg p-4 border-2 border-transparent hover:border-primary transition-all dark:bg-slate-900 dark:border-slate-800 dark:hover:border-blue-400/70"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="text-sm font-semibold text-foreground dark:text-slate-100">
                        {detail.type || `评分项 ${idx + 1}`}
                      </div>
                      {typeof detail.score === 'number' && (
                        <div className="text-sm font-semibold text-primary dark:text-blue-300">
                          {detail.score}
                        </div>
                      )}
                    </div>
                    {detail.reason && (
                      <p className="text-sm text-foreground mt-2 whitespace-pre-wrap dark:text-slate-100">
                        {detail.reason}
                      </p>
                    )}
                    {typeof detail.question_idx === 'number' && (
                      <div className="text-xs text-gray-500 mt-2 uppercase tracking-wide dark:text-slate-400">
                        question_idx: {detail.question_idx}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default MetricsPanel;
