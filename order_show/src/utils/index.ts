import dayjs from 'dayjs';
import utc from 'dayjs/plugin/utc';
import { Message, OrderAttr, GptEval } from '../types';

// 启用UTC插件
dayjs.extend(utc);

const UTC_OFFSET_HOURS = 8;

// 时间戳转字符串 (UTC+8)
export const tsMsToStr = (tsMs: number): string => {
  return dayjs(tsMs).utc().add(UTC_OFFSET_HOURS, 'hour').format('YYYY-MM-DD HH:mm:ss');
};

export const utcMsToUtc8InputValue = (tsMs: number): string => {
  return dayjs(tsMs).utc().add(UTC_OFFSET_HOURS, 'hour').format('YYYY-MM-DDTHH:mm');
};

export const utc8InputValueToUtcMs = (value: string): number => {
  if (!value) return 0;
  const parsed = dayjs.utc(value);
  if (!parsed.isValid()) return 0;
  return parsed.subtract(UTC_OFFSET_HOURS, 'hour').valueOf();
};

export const localInputValueToUtc8InputValue = (value: string): string => {
  if (!value) return '';
  if (value.length < 16) return value;
  const parsed = dayjs(value);
  if (!parsed.isValid()) return value;
  return parsed.utc().add(UTC_OFFSET_HOURS, 'hour').format('YYYY-MM-DDTHH:mm');
};

// 获取嵌套属性值
export const getValueByDictPath = (obj: Record<string, unknown>, path: string): unknown => {
  const keys = path.split('.');
  let result = obj;
  for (const key of keys) {
    if (result && typeof result === 'object' && key in result) {
      result = result[key] as Record<string, unknown>;
    } else {
      return undefined;
    }
  }
  return result;
};

// 格式化数字为百分比
export const formatPercent = (value: number): string => {
  if (Math.abs(value) < 1) {
    return `${(value * 100).toFixed(2)}%`;
  }
  return `${value.toFixed(2)}%`;
};

// 格式化时间戳为列表显示格式
export const formatOrderIdForList = (orderId: string, index: number): string => {
  const tsMs = parseInt(orderId.split('_').pop() || '0', 10);
  const tsStr = tsMsToStr(tsMs);
  return `[${index}] | ${tsStr} | ${orderId}`;
};

// 解析订单ID从显示字符串中
export const parseOrderIdFromList = (displayStr: string): string => {
  if (displayStr.includes('|')) {
    return displayStr.split('|').pop()?.trim() || displayStr;
  }
  return displayStr;
};

// 复制文本到剪贴板，兼容非安全上下文
export const copyTextToClipboard = async (text: string): Promise<boolean> => {
  if (!text) return false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (err) {
    console.error('Clipboard API failed:', err);
  }

  try {
    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.top = '-1000px';
    textarea.style.left = '-1000px';
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    const success = document.execCommand('copy');
    document.body.removeChild(textarea);
    return success;
  } catch (err) {
    console.error('execCommand copy failed:', err);
  }

  return false;
};

// 过滤非easy消息
export const filterNonEasyMessages = (messages: Message[]): Message[] => {
  return messages.filter((msg) => !msg.is_easy);
};

// 过滤easy消息
export const filterEasyMessages = (messages: Message[]): Message[] => {
  return messages.filter((msg) => msg.is_easy);
};

// 消息按时间排序
export const sortMessagesByTime = (messages: Message[]): Message[] => {
  return [...messages].sort((a, b) => a.ts_ms - b.ts_ms);
};

// 评估GPT详情
export const parseGptEval = (evalStr: unknown): GptEval => {
  if (!evalStr) return {};
  if (typeof evalStr === 'object') {
    return evalStr as GptEval;
  }
  if (typeof evalStr !== 'string') {
    return {};
  }
  try {
    return JSON.parse(evalStr) as GptEval;
  } catch {
    try {
      return new Function(`return (${evalStr})`)() as GptEval;
    } catch {
      return {};
    }
  }
};

// 检查是否是最后一个订单
export const isLastOrder = (
  orderId: string,
  userOrderIds: string[]
): boolean => {
  return userOrderIds.length === 0 || userOrderIds[userOrderIds.length - 1] === orderId;
};
