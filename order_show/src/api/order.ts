import api from './index';
import {
  FilterResponse,
  OrderMessagesResponse,
  OrderAttr,
  SummaryResponse,
  MetricsResponse,
} from '../types';

export interface ConditionReq {
  user?: string;
  conds: string;
  begin_time: number;
  end_time: number;
  cond2val: Record<string, string>;
  textsearch: string;
  textsearch_area: string;
}

// 健康检查
export const checkHealthy = async (): Promise<boolean> => {
  try {
    const response = await api.get('/healthy');
    return response.status === 200;
  } catch (error) {
    console.error('Health check failed:', error);
    return false;
  }
};

// 获取筛选条件
export const getConditions = async (params: ConditionReq): Promise<FilterResponse> => {
  const response = await api.post('/condition', params);
  return response.data;
};

// 获取订单消息
export const getOrderMessages = async (orderId: string): Promise<OrderMessagesResponse> => {
  const response = await api.get(`/api/messages/${orderId}`);
  return response.data;
};

// 获取订单属性
export const getOrderAttrs = async (orderId: string): Promise<OrderAttr> => {
  const response = await api.get(`/order_attrs/${orderId}`);
  return response.data;
};

// 获取订单摘要
export const getOrderSummary = async (orderId: string): Promise<SummaryResponse> => {
  const response = await api.get(`/summary/${orderId}`);
  return response.data;
};

// 获取指标数据
export const getMetrics = async (
  orderIds: string[],
  groupSize: string
): Promise<MetricsResponse> => {
  const response = await api.post('/metrics', {
    order_ids: orderIds,
    group_size: groupSize,
  });
  return response.data;
};
