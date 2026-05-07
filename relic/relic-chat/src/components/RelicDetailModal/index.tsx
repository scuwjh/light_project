import { useState, useEffect, useCallback } from 'react';
import { Modal, Spin, Tag } from 'antd';
import { useRelicStore } from '@/stores/relicStore';
import { getRelicDetailById } from '@/services/api';
import type { RelicDetail } from '@/types';
import styles from './index.module.css';

export function RelicDetailModal() {
  const [visible, setVisible] = useState(false);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<RelicDetail | null>(null);

  const { getRelic, addRelic, relics, fetchIdentifiedRelics } = useRelicStore();

  // 确保 relics 数据已加载
  useEffect(() => {
    if (Object.keys(relics).length === 0) {
      fetchIdentifiedRelics();
    }
  }, [relics, fetchIdentifiedRelics]);

  // 将 senderId 转换为正确的 relic_id 格式
  const resolveRelicId = useCallback((senderId: string): string => {
    // 如果已经是 relic_xxx 格式，直接返回
    if (senderId.startsWith('relic_')) {
      return senderId;
    }

    // 在 relics map 中通过 name 查找对应的 relic_id
    const relicEntry = Object.values(relics).find(r => r.name === senderId);
    if (relicEntry?.id) {
      return relicEntry.id;
    }

    // 尝试直接通过 id 查找
    const cached = getRelic(senderId);
    if (cached?.id) {
      return cached.id;
    }

    return senderId;
  }, [relics, getRelic]);

  useEffect(() => {
    const handleShowDetail = async (e: CustomEvent<{ relicId: string }>) => {
      const { relicId } = e.detail;
      setVisible(true);

      // 1. 首先尝试直接用 senderId 查找缓存
      let cached = getRelic(relicId);
      if (cached && cached.name) {
        setDetail(cached);
        return;
      }

      // 2. 尝试转换为 relic_id 格式后查找
      const resolvedId = resolveRelicId(relicId);
      cached = getRelic(resolvedId);
      if (cached && cached.name) {
        setDetail(cached);
        return;
      }

      // 3. 通过 name 在所有 relics 中查找
      const relicEntry = Object.values(relics).find(r => r.name === relicId);
      if (relicEntry) {
        // 尝试获取完整详情
        setLoading(true);
        try {
          const data = await getRelicDetailById(relicEntry.id);
          addRelic(data);
          setDetail(data);
        } catch {
          // 如果 API 失败，使用已有数据
          setDetail(relicEntry);
        } finally {
          setLoading(false);
        }
        return;
      }

      // 4. 如果都找不到，尝试直接调用 API
      setLoading(true);
      try {
        const data = await getRelicDetailById(resolvedId);
        addRelic(data);
        setDetail(data);
      } catch (error) {
        console.error('Failed to fetch relic detail:', error);
      } finally {
        setLoading(false);
      }
    };

    window.addEventListener('show-relic-detail', handleShowDetail as EventListener);
    return () => {
      window.removeEventListener('show-relic-detail', handleShowDetail as EventListener);
    };
  }, [getRelic, addRelic, resolveRelicId, relics]);

  const handleClose = () => {
    setVisible(false);
    setDetail(null);
  };

  return (
    <Modal
      title={detail?.name || '文物详情'}
      open={visible}
      onCancel={handleClose}
      footer={null}
      width={600}
    >
      {loading ? (
        <div className={styles.loading}>
          <Spin size="large" />
        </div>
      ) : detail ? (
        <div className={styles.content}>
          <div className={styles.header}>
            <img
              src={detail.avatar || '/default-relic-avatar.svg'}
              alt={detail.name}
              className={styles.avatar}
            />
            <div className={styles.info}>
              {detail.identify_title && (
                <p className={styles.title}>{detail.identify_title}</p>
              )}
              {detail.identify_subtitle && (
                <p className={styles.subtitle}>{detail.identify_subtitle}</p>
              )}
              <p className={styles.meta}>
                {detail.identify_epoch && <span>时代：{detail.identify_epoch}</span>}
                {detail.identify_location && <span>出土地：{detail.identify_location}</span>}
              </p>
            </div>
          </div>

          {/* 文物性格 */}
          {detail.personality && (
            <div className={styles.section}>
              <h4>性格特点</h4>
              <p className={styles.personality}>{detail.personality}</p>
            </div>
          )}

          {/* 话题标签 */}
          {detail.topics && detail.topics.length > 0 && (
            <div className={styles.section}>
              <h4>擅长话题</h4>
              <div className={styles.tags}>
                {detail.topics.map((topic, index) => (
                  <Tag key={index} color="blue">{topic}</Tag>
                ))}
              </div>
            </div>
          )}

          {/* 关键词标签 */}
          {detail.keywords && detail.keywords.length > 0 && (
            <div className={styles.section}>
              <h4>关键词</h4>
              <div className={styles.tags}>
                {detail.keywords.map((keyword, index) => (
                  <Tag key={index} color="green">{keyword}</Tag>
                ))}
              </div>
            </div>
          )}

          {/* 扩展信息 */}
          {(detail.identify_extended_info || detail.identify_info) && (
            <div className={styles.description}>
              <h4>详细介绍</h4>
              <p>{detail.identify_extended_info || detail.identify_info}</p>
            </div>
          )}

          {/* 生活快照图 */}
          {detail.life_snapshot_url && (
            <div className={styles.section}>
              <h4>生活快照</h4>
              <img
                src={detail.life_snapshot_url}
                alt={`${detail.name} 生活快照`}
                className={styles.snapshot}
              />
            </div>
          )}
        </div>
      ) : null}
    </Modal>
  );
}
