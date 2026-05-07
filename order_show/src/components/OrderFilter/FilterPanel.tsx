import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Condition } from '../../types';
import { Eye, EyeOff } from 'lucide-react';
import { getConditions, ConditionReq } from '../../api/order';
import {
  localInputValueToUtc8InputValue,
  utc8InputValueToUtcMs,
  utcMsToUtc8InputValue,
} from '../../utils';
import { FlatCard, FlatInput, FlatSelect, FlatButton } from '../BauhausUI';
import { DateRangePicker } from '../DateRangePicker';

// localStorage 缓存键名
const CACHE_KEYS = {
  filterSql: 'order_query_filter_sql',
  beginTime: 'order_query_begin_time',
  endTime: 'order_query_end_time',
  specOrderId: 'order_query_spec_order_id',
  textSearch: 'order_query_text_search',
  textSearchArea: 'order_query_text_search_area',
  cond2val: 'order_query_cond2val',
  cond2disabled: 'order_query_cond2disabled',
} as const;

// 从 localStorage 安全读取数据
const loadFromStorage = <T,>(key: string, defaultValue: T): T => {
  try {
    const stored = localStorage.getItem(key);
    if (stored === null) return defaultValue;
    return JSON.parse(stored);
  } catch {
    return defaultValue;
  }
};

// 保存数据到 localStorage
const saveToStorage = (key: string, value: unknown): void => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
    console.warn(`Failed to save ${key} to localStorage:`, e);
  }
};

interface FilterPanelProps {
  onFilterChange: (params: {
    conditions: Condition[];
    orderIds: string[];
    cond2val: Record<string, string>;
  }) => void;
}

const FilterPanel: React.FC<FilterPanelProps> = ({ onFilterChange }) => {
  const [searchParams] = useSearchParams();
  const urlOrderId = searchParams.get('order_id');

  // 从 localStorage 加载缓存或使用默认值
  const [filterSql, setFilterSql] = useState(() => loadFromStorage(CACHE_KEYS.filterSql, ''));
  // 默认最近7天
  const [beginTime, setBeginTime] = useState(() => {
    const cached = localStorage.getItem(CACHE_KEYS.beginTime);
    if (cached !== null) return JSON.parse(cached);
    const sevenDaysAgoMs = Date.now() - 7 * 24 * 60 * 60 * 1000;
    return utcMsToUtc8InputValue(sevenDaysAgoMs);
  });
  const [endTime, setEndTime] = useState(() => {
    const cached = localStorage.getItem(CACHE_KEYS.endTime);
    if (cached !== null) return JSON.parse(cached);
    const nowMs = Date.now();
    return utcMsToUtc8InputValue(nowMs);
  });
  const [specOrderId, setSpecOrderId] = useState(() => {
    // 如果 URL 有 order_id,优先使用 URL 的,否则使用缓存的
    return urlOrderId || loadFromStorage(CACHE_KEYS.specOrderId, '');
  });
  const [textSearch, setTextSearch] = useState(() => loadFromStorage(CACHE_KEYS.textSearch, ''));
  const [textSearchArea, setTextSearchArea] = useState(() => loadFromStorage(CACHE_KEYS.textSearchArea, 'all'));
  const [conditions, setConditions] = useState<Condition[]>([]);
  const [cond2val, setCond2val] = useState<Record<string, string>>(() => loadFromStorage(CACHE_KEYS.cond2val, {}));
  const [cond2disabled, setCond2disabled] = useState<Record<string, boolean>>(
    () => loadFromStorage(CACHE_KEYS.cond2disabled, {})
  );
  const [cond2cachedCondition, setCond2cachedCondition] = useState<Record<string, Condition>>({});
  const [loading, setLoading] = useState(false);
  const [orderCount, setOrderCount] = useState(0);
  const hasInitialized = useRef(false);
  const shouldSkipCondQuery = useRef(!!urlOrderId); // 如果有 URL order_id,标记需要跳过条件查询

  // 初始化：如果 URL 有 order_id,优先处理
  useEffect(() => {
    if (urlOrderId && !hasInitialized.current) {
      hasInitialized.current = true;
      // 直接使用 URL 的 order_id
      onFilterChange({
        conditions: [],
        orderIds: [urlOrderId],
        cond2val: {},
      });
      setOrderCount(1);
    }
  }, [urlOrderId, onFilterChange]);

  // 保存 filterSql 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.filterSql, filterSql);
  }, [filterSql]);

  // 保存 beginTime 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.beginTime, beginTime);
  }, [beginTime]);

  // 保存 endTime 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.endTime, endTime);
  }, [endTime]);

  // 保存 specOrderId 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.specOrderId, specOrderId);
  }, [specOrderId]);

  // 保存 textSearch 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.textSearch, textSearch);
  }, [textSearch]);

  // 保存 textSearchArea 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.textSearchArea, textSearchArea);
  }, [textSearchArea]);

  // 保存 cond2val 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.cond2val, cond2val);
  }, [cond2val]);

  // 保存 cond2disabled 到 localStorage
  useEffect(() => {
    saveToStorage(CACHE_KEYS.cond2disabled, cond2disabled);
  }, [cond2disabled]);

  // 清除所有缓存
  const clearCache = () => {
    Object.values(CACHE_KEYS).forEach((key) => localStorage.removeItem(key));
    // 重置状态
    setFilterSql('');
    setBeginTime('');
    setEndTime('');
    setSpecOrderId('');
    setTextSearch('');
    setTextSearchArea('all');
    setCond2val({});
    setCond2disabled({});
    setCond2cachedCondition({});
    setConditions([]);
    setOrderCount(0);
  };

  // 使用 ref 存储最新的 filterSql，避免闭包问题
  const filterSqlRef = useRef(filterSql);
  useEffect(() => {
    filterSqlRef.current = filterSql;
  }, [filterSql]);

  // 缓存启用状态下的条件数据，禁用时保持一致显示
  useEffect(() => {
    if (conditions.length === 0) return;
    setCond2cachedCondition((prev) => {
      const next = { ...prev };
      conditions.forEach((condition) => {
        if (!cond2disabled[condition.name]) {
          next[condition.name] = condition;
        }
      });
      return next;
    });
  }, [conditions, cond2disabled]);

  const parseFilterSql = (input: string): string[] =>
    input
      .split(',')
      .map((cond) => cond.trim())
      .filter(Boolean);

  const buildEnabledCondNames = (
    input: string,
    nextCond2disabled: Record<string, boolean>
  ): string[] => parseFilterSql(input).filter((cond) => !nextCond2disabled[cond]);

  const buildEffectiveCond2val = (
    nextCond2val: Record<string, string> = cond2val,
    nextCond2disabled: Record<string, boolean> = cond2disabled,
    enabledCondNames?: string[]
  ) => {
    const allowedNames = new Set(enabledCondNames || parseFilterSql(filterSqlRef.current || ''));
    return Object.fromEntries(
      Object.entries(nextCond2val).filter(
        ([key, value]) => value && !nextCond2disabled[key] && allowedNames.has(key)
      )
    );
  };

  // 获取筛选条件
  const fetchConditions = async (
    params: Partial<ConditionReq> & { cond2disabled?: Record<string, boolean> }
  ) => {
    setLoading(true);
    try {
      const nextCond2disabled = params.cond2disabled || cond2disabled;
      const enabledCondNames = buildEnabledCondNames(filterSqlRef.current || '', nextCond2disabled);
      const effectiveCond2val = buildEffectiveCond2val(
        params.cond2val || cond2val,
        nextCond2disabled,
        enabledCondNames
      );
      const req: ConditionReq = {
        user: '',
        conds: enabledCondNames.join(','), // 使用 ref 获取最新的 filterSql
        begin_time: params.begin_time || 0,
        end_time: params.end_time || 0,
        cond2val: effectiveCond2val,
        textsearch: textSearch,
        textsearch_area: textSearchArea,
      };
      const response = await getConditions(req);
      setConditions(response.condition);
      setOrderCount(response.order_ids.length);
      onFilterChange({
        conditions: response.condition,
        orderIds: response.order_ids,
        cond2val: effectiveCond2val,
      });
    } catch (error) {
      console.error('Failed to fetch conditions:', error);
    } finally {
      setLoading(false);
    }
  };

  // 监听筛选参数变化（全部改为手动触发，只保留 cond2val/cond2disabled 因为条件选择需要联动）
  useEffect(() => {
    // 如果标记了需要跳过条件查询,直接返回
    if (shouldSkipCondQuery.current) {
      shouldSkipCondQuery.current = false; // 重置标记,只跳过第一次
      return;
    }

    // 计算时间范围（如果没有选择时间，使用最近一个月）
    const now = Date.now();
    const oneMonthAgo = now - 30 * 24 * 60 * 60 * 1000;
    const beginTimeMs = beginTime ? utc8InputValueToUtcMs(beginTime) : oneMonthAgo;
    const endTimeMs = endTime ? utc8InputValueToUtcMs(endTime) : now;
    fetchConditions({
      begin_time: beginTimeMs,
      end_time: endTimeMs,
      cond2val: cond2val, // 传递用户已选择的条件值
      cond2disabled: cond2disabled,
    });
  }, [cond2val, cond2disabled]);

  // 处理条件选择变化
  const handleConditionChange = (conditionName: string, value: string) => {
    const newCond2val = { ...cond2val, [conditionName]: value };
    setCond2val(newCond2val);

    // 重新获取条件（包含新的筛选值）
    const beginTimeMs = beginTime ? utc8InputValueToUtcMs(beginTime) : 0;
    const endTimeMs = endTime ? utc8InputValueToUtcMs(endTime) : 0;
    fetchConditions({
      begin_time: beginTimeMs,
      end_time: endTimeMs,
      cond2val: newCond2val,
      cond2disabled: cond2disabled,
    });
  };

  const handleToggleConditionDisabled = (conditionName: string) => {
    setCond2disabled((prev) => ({
      ...prev,
      [conditionName]: !prev[conditionName],
    }));
  };

  // 处理直接输入order_id - 只更新状态
  const handleSpecOrderIdChange = (value: string) => {
    setSpecOrderId(value);
  };

  // 处理 order_id 失去焦点时触发请求
  const handleSpecOrderIdBlur = () => {
    if (specOrderId) {
      onFilterChange({
        conditions,
        orderIds: [specOrderId],
        cond2val: buildEffectiveCond2val(),
      });
      setOrderCount(1);
    }
  };

  // 处理 order_id 回车触发请求
  const handleSpecOrderIdKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      if (specOrderId) {
        onFilterChange({
          conditions,
          orderIds: [specOrderId],
          cond2val: buildEffectiveCond2val(),
        });
        setOrderCount(1);
      }
      // 让 FlatInput 失去焦点
      (e.target as HTMLInputElement).blur();
    }
  };

  // 处理关键词搜索（手动触发）
  const handleTextSearchKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      const now = Date.now();
      const oneMonthAgo = now - 30 * 24 * 60 * 60 * 1000;
      const beginTimeMs = beginTime ? utc8InputValueToUtcMs(beginTime) : oneMonthAgo;
      const endTimeMs = endTime ? utc8InputValueToUtcMs(endTime) : now;
      fetchConditions({
        begin_time: beginTimeMs,
        end_time: endTimeMs,
        cond2val,
        cond2disabled,
      });
    }
  };

  // 处理搜索按钮点击
  const handleSearchClick = () => {
    // 如果有输入 order_id，优先使用它
    if (specOrderId) {
      onFilterChange({
        conditions,
        orderIds: [specOrderId],
        cond2val: buildEffectiveCond2val(),
      });
      setOrderCount(1);
      return;
    }

    const now = Date.now();
    const oneMonthAgo = now - 30 * 24 * 60 * 60 * 1000;
    const beginTimeMs = beginTime ? utc8InputValueToUtcMs(beginTime) : oneMonthAgo;
    const endTimeMs = endTime ? utc8InputValueToUtcMs(endTime) : now;
    fetchConditions({
      begin_time: beginTimeMs,
      end_time: endTimeMs,
      cond2val,
      cond2disabled,
    });
  };

  // 处理筛选项输入框回车
  const handleFilterSqlKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      handleSearchClick();
    }
  };

  const filterCondNames = Array.from(new Set(parseFilterSql(filterSql)));
  const conditionMap = new Map(conditions.map((condition) => [condition.name, condition]));
  const displayConditions = filterCondNames.map((name) => {
    return (
      conditionMap.get(name) ||
      cond2cachedCondition[name] ||
      ({ name, items: [] } as Condition)
    );
  });

  return (
    <div className="space-y-4" translate="no">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <FlatCard className="bg-white dark:bg-slate-900" title="搜索筛选">
          <div className="space-y-3">
            <FlatInput
              label="输入筛选项"
              value={filterSql}
              onChange={(e) => setFilterSql(e.target.value)}
              onKeyDown={handleFilterSqlKeyDown}
              placeholder="例如: ai,product,ord_type (逗号分隔)"
            />

            {/* 日期范围选择器 */}
            <DateRangePicker
              label="时间范围 (UTC+8)"
              startDate={beginTime ? new Date(beginTime) : null}
              endDate={endTime ? new Date(endTime) : null}
              onChange={(start, end) => {
                setBeginTime(start ? utcMsToUtc8InputValue(start.getTime()) : '');
                setEndTime(end ? utcMsToUtc8InputValue(end.getTime()) : '');
              }}
            />

            <FlatInput
              label="直接输入 order_id"
              value={specOrderId}
              onChange={(e) => handleSpecOrderIdChange(e.target.value)}
              onBlur={handleSpecOrderIdBlur}
              onKeyDown={handleSpecOrderIdKeyDown}
              placeholder="输入后按回车或失去焦点确认"
            />

            <div className="grid grid-cols-3 gap-3">
              <FlatInput
                label="输入搜索关键词"
                value={textSearch}
                onChange={(e) => setTextSearch(e.target.value)}
                onKeyDown={handleTextSearchKeyDown}
                placeholder="支持 U: / A: 前缀"
                className="col-span-2"
              />
              <FlatSelect
                label="搜索范围"
                value={textSearchArea}
                onChange={(val) => setTextSearchArea(val)}
                options={[
                  { label: '全部', value: 'all' },
                  { label: 'Easy消息', value: 'easy' },
                  { label: '订单消息', value: 'order' },
                ]}
              />
            </div>

            <div className="flex gap-2">
              <FlatButton
                onClick={handleSearchClick}
                className="flex-1 disabled:opacity-70"
                disabled={loading}
              >
                {loading && <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2" />}
                <span>搜索</span>
              </FlatButton>
              <a
                href="https://lightweight.feishu.cn/wiki/HdRgw52jFiYqCbkddg4cqqG6ntf"
                target="_blank"
                rel="noopener noreferrer"
                className="flex-1"
              >
                <FlatButton className="w-full" variant="outline">
                  支持的搜索项
                </FlatButton>
              </a>
            </div>
          </div>
        </FlatCard>

        <FlatCard className="bg-gray-50/70 dark:bg-slate-900" title="筛选条件">
          <div className="flex justify-between items-center text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-slate-500 mb-4">
            <span>匹配: {displayConditions.length} 类</span>
            <span className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded dark:bg-blue-900/40 dark:text-blue-200">
              {orderCount || '--'} 条订单
            </span>
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-8">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500" />
            </div>
          ) : displayConditions.length === 0 ? (
            <p className="text-gray-500 dark:text-slate-400 text-center py-6 text-sm">
              请先输入筛选项（如 ai,product），条件会自动联动
            </p>
          ) : (
            <div className="space-y-2 pr-1">
              {displayConditions.map((condition) => (
                <ConditionSelect
                  key={condition.name}
                  condition={condition}
                  cachedCondition={cond2cachedCondition[condition.name]}
                  value={cond2val[condition.name]}
                  disabled={!!cond2disabled[condition.name]}
                  onChange={(val) => handleConditionChange(condition.name, val)}
                  onToggleDisabled={() => handleToggleConditionDisabled(condition.name)}
                />
              ))}
            </div>
          )}

          <div className="flex gap-2 mt-4 pt-3 border-t border-gray-200/70 dark:border-slate-800">
            <span className="text-xs text-gray-400 dark:text-slate-500">自动联动刷新</span>
            <button
              onClick={clearCache}
              className="text-xs text-red-400 hover:text-red-600 ml-auto hover:underline"
            >
              清除缓存
            </button>
          </div>
        </FlatCard>
      </div>
    </div>
  );
};

// 条件选择组件
interface ConditionSelectProps {
  condition: Condition;
  cachedCondition?: Condition;
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
  onToggleDisabled: () => void;
}

const ConditionSelect: React.FC<ConditionSelectProps> = ({
  condition,
  cachedCondition,
  value,
  disabled,
  onChange,
  onToggleDisabled,
}) => {
  const displayCondition = disabled && cachedCondition ? cachedCondition : condition;
  // 计算非空值总数
  const hasScoreSum = displayCondition.items
    .filter((item) => item.val !== '?')
    .reduce((sum, item) => sum + item.count, 0);

  // 生成选项列表（排除值为 "?" 的选项）
  const validItems = displayCondition.items.filter((item) => item.val !== '?');
  const optionCount = validItems.length;
  const options = validItems.map((item) => ({
    label: `${item.val} [${item.count} / ${(item.precent * 100).toFixed(2)}%]`,
    value: item.val,
  }));
  if (value && !options.some((option) => option.value === value)) {
    const cachedItem = cachedCondition?.items.find((item) => item.val === value);
    const cachedLabel = cachedItem
      ? `${cachedItem.val} [${cachedItem.count} / ${(cachedItem.precent * 100).toFixed(2)}%]`
      : value;
    options.unshift({ label: cachedLabel, value });
  }

  return (
    <div className="flex items-stretch gap-2">
      <div
        className={`flex-1 bg-white rounded border border-gray-100 hover:border-blue-300 transition-all p-2 dark:bg-slate-900 dark:border-slate-800 dark:hover:border-blue-500/70 ${
          disabled ? 'opacity-60' : ''
        }`}
      >
        <div className="flex items-center justify-between mb-1">
          <p className="text-[10px] uppercase tracking-wider text-gray-400 dark:text-slate-500">
            {displayCondition.name} · {optionCount} 类 · {hasScoreSum}
          </p>
          {disabled ? (
            <span className="text-[10px] font-semibold text-amber-600 dark:text-amber-300">已禁用</span>
          ) : null}
        </div>
        <FlatSelect
          options={options}
          value={value || ''}
          onChange={(val) => onChange(val)}
          placeholder="请选择"
          disabled={disabled}
        />
      </div>
      <button
        type="button"
        onClick={onToggleDisabled}
        className={`self-center h-8 w-8 rounded-full border transition-colors flex items-center justify-center ${
          disabled
            ? 'bg-gray-200 text-gray-600 border-gray-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
            : 'bg-white text-gray-500 border-gray-200 hover:border-blue-300 hover:text-blue-600 dark:bg-slate-900 dark:text-slate-400 dark:border-slate-700 dark:hover:text-blue-300'
        }`}
        title={disabled ? '启用该条件' : '临时禁用该条件'}
        aria-label={disabled ? '启用该条件' : '临时禁用该条件'}
      >
        {disabled ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}
      </button>
    </div>
  );
};

export default FilterPanel;
