import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import FilterPanel from '../components/OrderFilter/FilterPanel';
import OrderList from '../components/OrderList/OrderList';
import OrderDetail from '../components/OrderDetail/OrderDetail';
import { checkHealthy } from '../api/order';
import { Condition } from '../types';
import { BackgroundDecorations } from '../components/BauhausUI';

const OrderFilterPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedOrderId, setSelectedOrderId] = useState<string>(
    searchParams.get('order_id') || ''
  );
  const [orderIds, setOrderIds] = useState<string[]>([]);
  const [conditions, setConditions] = useState<Condition[]>([]);
  const [cond2val, setCond2val] = useState<Record<string, string>>({});
  const [healthy, setHealthy] = useState(true);

  // 滚动位置 ref
  const scrollYRef = useRef<number>(0);
  const lastOrderIdRef = useRef<string>('');
  const isInitialMount = useRef(true);
  const hasProcessedUrlParam = useRef(false); // 标记是否已处理 URL 参数

  // 保存滚动位置
  const saveScrollPosition = useCallback(() => {
    scrollYRef.current = window.scrollY;
  }, []);

  // 恢复滚动位置的辅助函数
  const doRestoreScroll = () => {
    window.scrollTo(0, scrollYRef.current);
  };

  // 恢复滚动位置（多次尝试，确保数据加载完成后生效）
  const restoreScrollPosition = useCallback(() => {
    if (isInitialMount.current) return;

    // 第一次尝试：渲染后立即恢复
    requestAnimationFrame(() => {
      doRestoreScroll();
    });

    // 第二次尝试：数据加载完成后（约 300ms）
    const timeout2 = setTimeout(() => {
      doRestoreScroll();
    }, 300);

    // 第三次尝试：确保所有动画完成（约 600ms）
    const timeout3 = setTimeout(() => {
      doRestoreScroll();
    }, 600);

    // 清理函数
    return () => {
      clearTimeout(timeout2);
      clearTimeout(timeout3);
    };
  }, []);

  // 检查是否是订单切换（而非首次加载）
  const isOrderSwitching = lastOrderIdRef.current !== '' && selectedOrderId !== lastOrderIdRef.current;

  // 标记初始加载完成
  useEffect(() => {
    const timer = setTimeout(() => {
      isInitialMount.current = false;
    }, 1000);
    return () => clearTimeout(timer);
  }, []);

  // 检查后端健康状态
  useEffect(() => {
    const check = async () => {
      const isHealthy = await checkHealthy();
      setHealthy(isHealthy);
    };
    check();
  }, []);

  // 处理筛选变化
  const handleFilterChange = (params: {
    conditions: Condition[];
    orderIds: string[];
    cond2val: Record<string, string>;
  }) => {
    setConditions(params.conditions);
    setOrderIds(params.orderIds);
    setCond2val(params.cond2val);

    // 检查 URL 是否有 order_id 参数
    const urlOrderId = searchParams.get('order_id');

    // 如果 URL 有 order_id 且在新的订单列表中,使用 URL 的
    if (urlOrderId && params.orderIds.includes(urlOrderId) && !hasProcessedUrlParam.current) {
      setSelectedOrderId(urlOrderId);
      lastOrderIdRef.current = urlOrderId;
      hasProcessedUrlParam.current = true; // 标记已处理
    }
    // 否则自动选择第一个订单
    else if (params.orderIds.length > 0 && (!urlOrderId || !params.orderIds.includes(urlOrderId))) {
      const firstOrderId = params.orderIds[0];
      setSelectedOrderId(firstOrderId);
      saveScrollPosition();
      lastOrderIdRef.current = firstOrderId;
      setSearchParams({ order_id: firstOrderId }, { replace: true });
    }
  };

  // 初始化时如果没有订单列表，不做处理
  useEffect(() => {
    if (orderIds.length > 0 && !selectedOrderId) {
      const firstOrderId = orderIds[0];
      setSelectedOrderId(firstOrderId);
      saveScrollPosition();
      lastOrderIdRef.current = firstOrderId;
      setSearchParams({ order_id: firstOrderId }, { replace: true });
    }
  }, [orderIds, selectedOrderId, setSearchParams]);

  // 监听 selectedOrderId 变化，恢复滚动位置
  useEffect(() => {
    if (isOrderSwitching) {
      restoreScrollPosition();
    }
    lastOrderIdRef.current = selectedOrderId;
  }, [selectedOrderId, isOrderSwitching, restoreScrollPosition]);

  // 处理订单选择
  const handleSelectOrder = (orderId: string) => {
    saveScrollPosition();
    setSelectedOrderId(orderId);
    setSearchParams({ order_id: orderId }, { replace: true });
  };

  if (!healthy) {
    return (
      <div className="card-muted text-center py-12">
        <div className="bg-red-50 border-l-4 border-red-500 p-4 mb-4 inline-block rounded-md dark:bg-red-900/40 dark:border-red-400">
          <p className="text-red-700 font-medium dark:text-red-100">
            数据服务器可能在重启，稍等一会就好
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative min-h-screen">
      <BackgroundDecorations />
      <div className="relative z-10 space-y-8">

        <div className="max-w-7xl mx-auto space-y-10">
          <FilterPanel onFilterChange={handleFilterChange} />

          <OrderList orderIds={orderIds} selectedOrderId={selectedOrderId} onSelectOrder={handleSelectOrder} />

          {selectedOrderId && (
            <div className="mt-6 space-y-4">
              <h3 className="text-xl font-bold text-foreground uppercase tracking-wide">
                订单详情
              </h3>
              <OrderDetail orderId={selectedOrderId} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default OrderFilterPage;
