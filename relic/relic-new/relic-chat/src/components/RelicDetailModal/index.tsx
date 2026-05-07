import { useState, useEffect } from 'react';
import { Modal, Spin, Tag, Empty } from 'antd';
import { useRelicStore } from '@/stores/relicStore';
import { getRelicDetailById } from '@/services/api';
import type { RelicDetail } from '@/types';
import styles from './index.module.css';

export function RelicDetailModal() {
  const [visible, setVisible] = useState(false);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<RelicDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { getRelic, addRelic } = useRelicStore();

  useEffect(() => {
    const handleShowDetail = async (e: CustomEvent<{ relicId: string }>) => {
      const { relicId } = e.detail;
      console.log('[RelicDetailModal] Received show-relic-detail event, relicId:', relicId);
      setVisible(true);
      setError(null);

      const cached = getRelic(relicId);
      console.log('[RelicDetailModal] Cached relic:', cached);

      // 如果缓存中有完整数据（包含 identify_title），直接显示
      if (cached && cached.name && cached.identify_title) {
        setDetail(cached);
        return;
      }

      // 缓存中没有完整数据，调用 API 获取
      setLoading(true);
      try {
        console.log('[RelicDetailModal] Calling API for relicId:', relicId);
        const data = await getRelicDetailById(relicId);
        console.log('[RelicDetailModal] API response:', data);
        addRelic(data);
        setDetail(data);
      } catch (err) {
        console.error('[RelicDetailModal] Failed to fetch relic detail:', err);
        // 如果 API 失败但有缓存数据，还是显示缓存
        if (cached && cached.name) {
          setDetail(cached);
        } else {
          setError('获取文物详情失败');
        }
      } finally {
        setLoading(false);
      }
    };

    window.addEventListener('show-relic-detail', handleShowDetail as EventListener);
    return () => {
      window.removeEventListener('show-relic-detail', handleShowDetail as EventListener);
    };
  }, [getRelic, addRelic]);

  const handleClose = () => {
    setVisible(false);
    setDetail(null);
    setError(null);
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
      ) : error ? (
        <div className={styles.loading}>
          <Empty description={error} />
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
