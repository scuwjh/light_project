// 消息类型
export interface Message {
  from_user: boolean;
  text: string;
  ts_ms: number;
  is_easy: boolean;
  role?: string;
  attr?: string;
}

// 条件选项
export interface ConditionItem {
  val: string;
  precent: number;
  count: number;
}

// 条件组
export interface Condition {
  name: string;
  items: ConditionItem[];
}

// 筛选响应
export interface FilterResponse {
  condition: Condition[];
  order_ids: string[];
}

// 订单消息响应
export interface OrderMessagesResponse {
  result: Message[];
  order_ids: string[];
  is_last_order: boolean;
}

// 订单属性
export interface OrderAttr {
  ai?: string | boolean;
  product?: string;
  ticktime?: number;
  total_cost?: number;
  ord_type?: string;
  order_price?: number;
  gpt_score?: number;
  country?: string;
  channel?: string;
  sentence2label?: Record<string, string>;
  text_events?: Record<string, string>;
  timelines?: Timeline[];
  purchase_record?: PurchaseRecord[];
  ab_test?: Record<string, string>;
  gpt_eval?: string;
  gpt_add_results?: unknown[];
  ruq_think?: unknown;
  before_reading_think?: unknown;
  ruq_v2_raw?: unknown;
  ruq_v2_think?: unknown;
  user_easy_msg_num?: number;
  advisor_easy_msg_num?: number;
}

export interface Timeline {
  text: string;
  ts_ms: number;
}

export interface PurchaseRecord {
  created_at: number;
  is_refund?: number;
}

// GPT评估详情
export interface GptEvalScoreDetail {
  type?: string;
  score?: number;
  reason?: string;
  question_idx?: number;
}

export interface GptEvalScore {
  base_score?: number;
  final_score?: number;
  scoring_details?: GptEvalScoreDetail[];
}

export interface GptEvalDetail {
  score?: GptEvalScore;
  is_valid_order?: boolean;
  red_flag_detected?: boolean;
  validity_analysis?: string;
  red_flags_analysis?: unknown[];
}

export interface GptEval {
  gpt_score?: number;
  gpt_detail?: GptEvalDetail;
}

// Summary 响应
export interface SummaryResponse {
  user_profile: {
    problem: string;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

// 指标数据
export interface MetricsData {
  [date: string]: {
    [metric: string]: number;
  };
}

// 指标响应
export interface MetricsResponse {
  human_date2metrics: MetricsData;
  ai_date2metrics: MetricsData;
}

// 搜索参数
export interface SearchParams {
  filterSql: string;
  beginTime: number;
  endTime: number;
  cond2val: Record<string, string>;
  textSearch: string;
  textSearchArea: string;
  specOrderId: string;
}
