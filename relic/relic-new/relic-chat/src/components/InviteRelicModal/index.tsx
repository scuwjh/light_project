import { useState, useEffect, useRef } from 'react';
import { Button } from 'antd';
import { CloseOutlined, PlusOutlined } from '@ant-design/icons';
import { useConversationStore } from '@/stores/conversationStore';
import { respondToInvitation } from '@/services/api';
import styles from './index.module.css';

interface InvitationData {
  invitation_id: string;
  inviter_id: string;
  inviter_name: string;
  target_relic_name: string;
  reason: string;
}

export function InviteRelicModal() {
  const [data, setData] = useState<InvitationData | null>(null);
  const [loading, setLoading] = useState(false);
  const currentId = useConversationStore((s) => s.currentId);
  // 记录当前正在邀请的文物ID
  const pendingInvitedRelicId = useRef<string | null>(null);

  useEffect(() => {
    const handler = (e: CustomEvent<InvitationData>) => {
      setData(e.detail);
    };
    window.addEventListener('relic-invitation', handler as EventListener);

    // 监听关闭邀请弹窗事件（当被邀请的文物发送第一条消息时关闭）
    const dismissHandler = () => {
      setData(null);
      pendingInvitedRelicId.current = null;
    };
    window.addEventListener('dismiss-invitation-modal', dismissHandler);

    return () => {
      window.removeEventListener('relic-invitation', handler as EventListener);
      window.removeEventListener('dismiss-invitation-modal', dismissHandler);
    };
  }, []);

  const dismiss = () => {
    setData(null);
    pendingInvitedRelicId.current = null;
  };

  const handleAccept = async () => {
    if (!data || !currentId) return;
    setLoading(true);
    try {
      await respondToInvitation(currentId, data.invitation_id, 'accept');
      // 记录被邀请的文物ID，用于后续关闭弹窗
      const relicId = data.target_relic_name;
      console.log('[InviteRelicModal] 邀请成功, relicId:', relicId);
      pendingInvitedRelicId.current = relicId;
      // 广播事件，通知其他组件有新的文物被邀请
      window.dispatchEvent(new CustomEvent('relic-invitation-accepted', {
        detail: { relicId }
      }));
    } finally {
      setLoading(false);
      // 不立即关闭弹窗，等待文物发送消息后再关闭
    }
  };

  const handleReject = async () => {
    if (!data || !currentId) return;
    // 先关闭弹窗
    dismiss();
    try {
      await respondToInvitation(currentId, data.invitation_id, 'reject');
    } catch {
      // 拒绝失败静默处理
    }
  };

  if (!data) return null;

  return (
    <div className={styles.card}>
      <div className={styles.header}>
        <span className={styles.title}>
          <PlusOutlined /> 文物联动建议
        </span>
        <button className={styles.close} onClick={handleReject}>
          <CloseOutlined />
        </button>
      </div>
      <div className={styles.body}>
        <p className={styles.desc}>
          <span className={styles.inviter}>{data.inviter_name}</span>
          {' 提议邀请 '}
          <span className={styles.target}>{data.target_relic_name}</span>
          {' 加入对话：'}
        </p>
        <blockquote className={styles.reason}>{data.reason}</blockquote>
      </div>
      <Button
        className={styles.acceptBtn}
        type="primary"
        block
        loading={loading}
        onClick={handleAccept}
      >
        邀请加入群聊
      </Button>
    </div>
  );
}
