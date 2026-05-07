import { Card, Tooltip } from 'antd';
import { useRelicStore } from '@/stores/relicStore';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import type { RelicBrief } from '@/types';
import styles from './index.module.css';

export function RecommendRelics() {
  const recommendedRelics = useRelicStore((s) => s.recommendedRelics);
  const addRelic = useRelicStore((s) => s.addRelic);
  const addConversation = useConversationStore((s) => s.addConversation);
  const addMessage = useMessageStore((s) => s.addMessage);

  const handleSelect = (relic: RelicBrief) => {
    const newConversation = {
      id: `conv_${Date.now()}`,
      title: `与${relic.name}的对话`,
      summary: `开始与${relic.name}聊天`,
      coverImage: relic.avatar,
      lastActiveTime: Date.now(),
      relicIds: [relic.id],
    };

    addRelic({
      id: relic.id,
      name: relic.name,
      avatar: relic.avatar,
      dynasty: '',
      origin: '',
      museum: '',
      description: '',
      images: [],
    });

    addConversation(newConversation);

    addMessage(newConversation.id, {
      id: `msg_${Date.now()}`,
      conversationId: newConversation.id,
      senderType: 'relic',
      senderId: relic.id,
      senderName: relic.name,
      senderAvatar: relic.avatar,
      type: 'text',
      content: `你好！我是${relic.name}，很高兴认识你。有什么想了解的吗？`,
      timestamp: Date.now(),
    });
  };

  if (recommendedRelics.length === 0) return null;

  return (
    <div className={styles.container}>
      <h4 className={styles.title}>推荐文物</h4>
      <div className={styles.grid}>
        {recommendedRelics.map((relic) => (
          <Card
            key={relic.id}
            hoverable
            className={styles.card}
            onClick={() => handleSelect(relic)}
          >
            <img src={relic.avatar} alt={relic.name} className={styles.avatar} />
            <span className={styles.name}>{relic.name}</span>
            <Tooltip title={relic.subtitle}>
              <span className={styles.subtitle}>{relic.subtitle}</span>
            </Tooltip>
          </Card>
        ))}
      </div>
    </div>
  );
}
