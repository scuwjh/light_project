import React, { useState, useEffect, useCallback } from 'react';
import { copyTextToClipboard, formatOrderIdForList, parseOrderIdFromList } from '../../utils';
import { FlatSelect, FlatAccordion, FlatButton } from '../BauhausUI';
import { Check, ChevronRight, Copy, Shuffle } from 'lucide-react';

interface OrderListProps {
  orderIds: string[];
  selectedOrderId?: string;
  onSelectOrder: (orderId: string) => void;
}

const OrderList: React.FC<OrderListProps> = ({ orderIds, selectedOrderId, onSelectOrder }) => {
  const [selectedOrder, setSelectedOrder] = useState('');
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);

  // 排序订单ID（按时间戳倒序）
  const sortedOrderIds = [...orderIds].sort((a, b) => {
    const tsA = parseInt(a.split('_').pop() || '0', 10);
    const tsB = parseInt(b.split('_').pop() || '0', 10);
    return tsB - tsA;
  });

  // 显示前200个订单
  const displayOrderIds = expanded ? sortedOrderIds : sortedOrderIds.slice(0, 200);
  const hasMore = sortedOrderIds.length > 200;

  // 生成选项列表
  const orderOptions = displayOrderIds.map((orderId, index) =>
    formatOrderIdForList(orderId, index)
  );

  // 获取当前选中的索引
  const getCurrentIndex = useCallback(() => {
    if (selectedOrderId && sortedOrderIds.includes(selectedOrderId)) {
      return sortedOrderIds.findIndex(id => id === selectedOrderId);
    }
    return 0;
  }, [selectedOrderId, sortedOrderIds]);

  // 选择订单的通用函数
  const selectOrderByIndex = useCallback((index: number) => {
    if (sortedOrderIds.length === 0) return;
    const validIndex = Math.max(0, Math.min(index, sortedOrderIds.length - 1));
    const orderId = sortedOrderIds[validIndex];
    const displayStr = formatOrderIdForList(orderId, validIndex);
    setSelectedOrder(displayStr);
    onSelectOrder(orderId);
  }, [sortedOrderIds, onSelectOrder]);

  // 初始化：默认选择第一个订单
  useEffect(() => {
    if (sortedOrderIds.length > 0 && !selectedOrder) {
      selectOrderByIndex(0);
    }
  }, [sortedOrderIds, selectedOrder, selectOrderByIndex]);

  // 同步父组件选择的订单（仅用于下拉框显示）
  useEffect(() => {
    if (selectedOrderId && sortedOrderIds.includes(selectedOrderId)) {
      const index = sortedOrderIds.findIndex(id => id === selectedOrderId);
      const displayStr = formatOrderIdForList(selectedOrderId, index);
      setSelectedOrder(displayStr);
    }
  }, [selectedOrderId, sortedOrderIds]);

  const handleSelect = (displayStr: string) => {
    setSelectedOrder(displayStr);
    const orderId = parseOrderIdFromList(displayStr);
    onSelectOrder(orderId);
  };

  // 上一个订单
  const handlePrev = () => {
    const currentIdx = getCurrentIndex();
    const newIndex = currentIdx > 0 ? currentIdx - 1 : sortedOrderIds.length - 1;
    selectOrderByIndex(newIndex);
  };

  // 下一个订单
  const handleNext = () => {
    const currentIdx = getCurrentIndex();
    const newIndex = currentIdx < sortedOrderIds.length - 1 ? currentIdx + 1 : 0;
    selectOrderByIndex(newIndex);
  };

  // 随机订单
  const handleRandom = () => {
    const randomIndex = Math.floor(Math.random() * sortedOrderIds.length);
    selectOrderByIndex(randomIndex);
  };

  const handleCopyOrderIds = async () => {
    if (sortedOrderIds.length === 0) return;
    try {
      const success = await copyTextToClipboard(JSON.stringify(sortedOrderIds, null, 2));
      if (!success) return;
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy order IDs:', err);
    }
  };

  if (orderIds.length === 0) {
    return (
      <div className="bg-white/70 border border-dashed border-gray-300 rounded-xl p-8 text-center dark:bg-slate-900/60 dark:border-slate-700">
        <p className="text-gray-500 font-medium dark:text-slate-300">未查询到订单</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl p-6 shadow-sm border border-gray-100 dark:bg-slate-900 dark:border-slate-800">
        {/* 第一行：下拉框和状态 */}
        <div className="flex flex-col md:flex-row gap-4 items-end mb-4">
          <div className="flex-1 w-full">
            <FlatSelect
              label="当前订单"
              options={orderOptions.map((option) => ({ label: option, value: option }))}
              value={selectedOrder}
              onChange={(val) => handleSelect(val)}
              placeholder="请选择订单..."
              className="w-full"
            />
          </div>
          <div className="flex gap-3 md:w-auto items-center shrink-0">
            <span className="text-xs font-bold uppercase tracking-wide text-gray-400 dark:text-slate-500">
              {sortedOrderIds.length} 条
            </span>
            <span className="px-3 py-2 rounded-full bg-emerald-100 text-emerald-700 text-xs font-semibold tracking-wide dark:bg-emerald-900/50 dark:text-emerald-200">
              自动倒序
            </span>
          </div>
        </div>
        {/* 第二行：导航按钮 */}
        <div className="flex gap-2">
          <FlatButton
            onClick={handlePrev}
            variant="outline"
            className="flex-1"
            icon={<ChevronIcon />}
          >
            上一个
          </FlatButton>
          <FlatButton
            onClick={handleNext}
            variant="outline"
            className="flex-1"
            icon={<ChevronRight className="w-4 h-4" />}
          >
            下一个
          </FlatButton>
          <FlatButton
            onClick={handleRandom}
            variant="secondary"
            className="flex-1"
            icon={<Shuffle className="w-4 h-4" />}
          >
            随机
          </FlatButton>
        </div>
      </div>

      <FlatAccordion
        title={`查看订单ID（前200） · ${sortedOrderIds.length} 个`}
        open={expanded}
        onToggle={(state) => setExpanded(state)}
        actions={(
          <button
            type="button"
            onClick={handleCopyOrderIds}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700 hover:bg-emerald-200 transition-colors dark:bg-emerald-900/40 dark:text-emerald-200 dark:hover:bg-emerald-900/60"
            title="复制全部订单ID"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? '已复制' : '复制全部'}
          </button>
        )}
      >
        <div className="bg-white rounded-md p-4 max-h-96 overflow-auto border border-gray-100 dark:bg-slate-900 dark:border-slate-800">
          <pre className="text-sm text-foreground whitespace-pre-wrap">
            {JSON.stringify(displayOrderIds, null, 2)}
          </pre>
        </div>
        {hasMore && !expanded && (
          <div className="text-gray-400 p-2 text-xs text-center mt-2 dark:text-slate-500">
            ... and more ({sortedOrderIds.length - displayOrderIds.length} 个)
          </div>
        )}
      </FlatAccordion>
    </div>
  );
};

// 向左箭头图标组件
const ChevronIcon = () => (
  <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="15 18 9 12 15 6"></polyline>
  </svg>
);

export default OrderList;
