import { useState, useEffect } from 'react';
import { Modal, Avatar } from 'antd';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { useRelicStore } from '@/stores/relicStore';
import { getRelicDetail } from '@/services/api';
import styles from './index.module.css';

interface InviteData {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  reason: string;
}

export function InviteRelicModal() {
  const [visible, setVisible] = useState(false);
  const [inviteData, setInviteData] = useState<InviteData | null>(null);

  const currentId = useConversationStore((s) => s.currentId);
  const addRelicToConversation = useConversationStore((s) => s.addRelicToConversation);
  const addMessage = useMessageStore((s) => s.addMessage);
  const addRelic = useRelicStore((s) => s.addRelic);

  useEffect(() => {
    const handleInvite = (e: CustomEvent<InviteData>) => {
      setInviteData(e.detail);
      setVisible(true);
    };

    window.addEventListener('relic-invite', handleInvite as EventListener);
    return () => {
      window.removeEventListener('relic-invite', handleInvite as EventListener);
    };
  }, []);

  const handleAccept = async () => {
    if (!inviteData || !currentId) return;

    addRelicToConversation(currentId, inviteData.relicId);

    addRelic({
      id: inviteData.relicId,
      name: inviteData.relicName,
      avatar: inviteData.relicAvatar,
      dynasty: '',
      origin: '',
      museum: '',
      description: '',
      images: [],
    });

    addMessage(currentId, {
      id: `msg_${Date.now()}`,
      conversationId: currentId,
      senderType: 'system',
      type: 'system',
      systemType: 'join',
      content: `${inviteData.relicName} 加入了群聊`,
      relicId: inviteData.relicId,
      relicName: inviteData.relicName,
      timestamp: Date.now(),
    });

    getRelicDetail(inviteData.relicId).then(addRelic).catch(console.error);

    setVisible(false);
    setInviteData(null);
  };

  const handleReject = () => {
    setVisible(false);
    setInviteData(null);
  };

  return (
    <Modal
      title="邀请新文物加入"
      open={visible}
      onOk={handleAccept}
      onCancel={handleReject}
      okText="同意"
      cancelText="拒绝"
      width={400}
    >
      {inviteData && (
        <div className={styles.content}>
          <Avatar src={inviteData.relicAvatar} size={64} />
          <div className={styles.info}>
            <h4>{inviteData.relicName}</h4>
            <p className={styles.reason}>{inviteData.reason}</p>
          </div>
        </div>
      )}
    </Modal>
  );
}
