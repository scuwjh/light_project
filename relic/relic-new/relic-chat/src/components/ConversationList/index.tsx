import { useState, useEffect, useRef } from 'react';
import { Input, Button, Empty, Modal, Upload, message, Checkbox, Avatar } from 'antd';
import { UploadOutlined, SearchOutlined, DeleteOutlined, PlusOutlined, CloseOutlined, DownOutlined, CameraOutlined, TeamOutlined } from '@ant-design/icons';
import { useConversationStore } from '@/stores/conversationStore';
import { useMessageStore } from '@/stores/messageStore';
import { useRelicStore } from '@/stores/relicStore';
import { recognizeRelic, getRelicDetailById, createGroupSession, deleteSession, getSessions } from '@/services/api';
import styles from './index.module.css';

export function ConversationList() {
  const [uploadModalVisible, setUploadModalVisible] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [creatingConversation, setCreatingConversation] = useState(false);
  const [selectedRelicIds, setSelectedRelicIds] = useState<string[]>([]);
  const [relicListExpanded, setRelicListExpanded] = useState(true);

  const {
    currentId,
    searchKeyword,
    setCurrentConversation,
    addConversation,
    deleteConversation,
    setSearchKeyword,
    getFilteredConversations,
    setConversations,
  } = useConversationStore();

  const { addMessage, deleteConversationMessages } = useMessageStore();
  const { addRelic, addRecognizedRelic, removeRecognizedRelic, getRecognizedRelics, fetchIdentifiedRelics, getRelic, relics } = useRelicStore();

  // 使用 ref 存储 relics，避免无限循环
  const relicsRef = useRef(relics);
  relicsRef.current = relics;

  const filteredConversations = getFilteredConversations();
  const recognizedRelics = getRecognizedRelics();

  // 组件加载时从后端获取已识别文物列表和会话列表
  useEffect(() => {
    // 先加载文物列表（用于获取真实头像），再加载会话列表
    fetchIdentifiedRelics().then(() => {
      // 文物列表加载完成后再加载会话列表
      getSessions()
        .then((sessions) => {
          // 转换后端会话格式为前端格式
          // 优先使用 relicStore 中缓存的真实头像，否则使用后端返回的头像
          const conversations = sessions.map((s) => {
            const firstRelicId = s.relics[0]?.id;
            const relicFromStore = firstRelicId ? relicsRef.current[firstRelicId] : undefined;
            const coverImage = relicFromStore?.avatar || s.relics[0]?.avatar || '';

            return {
              id: s.session_id,
              title: s.title,
              summary: s.last_message?.slice(0, 30) || '',
              coverImage,
              lastActiveTime: new Date(s.updated_at).getTime(),
              relicIds: s.relics.map((r) => r.id),
            };
          });
          setConversations(conversations);
        })
        .catch((err) => {
          console.error('获取会话列表失败:', err);
        });
    });
  }, [fetchIdentifiedRelics, setConversations]);

  const handleUpload = async (file: File) => {
    setUploading(true);
    try {
      const result = await recognizeRelic(file);

      // 获取文物详情
      const detail = await getRelicDetailById(result.relicId);

      addRelic({
        id: detail.id,
        relic_id: detail.relic_id,
        name: detail.name,
        avatar: detail.avatar || '',
        personality: detail.personality,
        topics: detail.topics,
        keywords: detail.keywords,
        life_snapshot_url: detail.life_snapshot_url,
        identify_title: detail.identify_title,
        identify_subtitle: detail.identify_subtitle,
        identify_epoch: detail.identify_epoch,
        identify_location: detail.identify_location,
        identify_extended_info: detail.identify_extended_info,
        identify_info: detail.identify_info,
        description: detail.description,
      });

      // 直接使用后端返回的 sessionId 创建会话
      const newConversation = {
        id: result.sessionId, // 使用后端返回的 session_id
        title: `与${result.relicName}的对话`,
        summary: result.greeting.slice(0, 30) + '...',
        coverImage: result.relicAvatar || '',
        lastActiveTime: Date.now(),
        relicIds: [result.relicId],
      };

      addConversation(newConversation);

      // 添加后端返回的问候消息
      addMessage(newConversation.id, {
        id: `msg_${Date.now()}`,
        conversationId: newConversation.id,
        senderType: 'relic',
        senderId: result.relicId,
        senderName: result.relicName,
        senderAvatar: result.relicAvatar || '',
        type: 'text',
        content: result.greeting,
        timestamp: Date.now(),
      });

      // 添加到已识别列表（本地选中状态）
      addRecognizedRelic(result.relicId);

      setUploadModalVisible(false);
      message.success(`识别成功：${result.relicName}`);

      // 刷新已识别文物列表（从后端获取最新数据）
      fetchIdentifiedRelics();
    } catch {
      message.error('识别失败，请重试');
    } finally {
      setUploading(false);
    }
  };

  const handleRemoveRelic = (relicId: string) => {
    removeRecognizedRelic(relicId);
    setSelectedRelicIds((prev) => prev.filter((id) => id !== relicId));
  };

  const handleToggleSelect = (relicId: string) => {
    setSelectedRelicIds((prev) =>
      prev.includes(relicId) ? prev.filter((id) => id !== relicId) : [...prev, relicId]
    );
  };

  const handleCreateConversation = async () => {
    if (selectedRelicIds.length < 1) {
      message.warning('请至少选择一个文物才能创建对话');
      return;
    }

    // 显示加载界面
    setCreatingConversation(true);

    try {
      // 调用后端 API 创建群聊
      const result = await createGroupSession({
        relic_ids: selectedRelicIds,
      });

      const firstRelic = result.members[0];

      // 使用后端返回的 session_id 创建会话
      const newConversation = {
        id: result.session_id,
        title: result.topic || `${firstRelic.name}等${result.members.length}件文物`,
        summary: result.members.map((r) => r.name).join('、'),
        coverImage: firstRelic.avatar || '',
        lastActiveTime: Date.now(),
        relicIds: selectedRelicIds,
      };

      addConversation(newConversation);

      // 添加第一个文物的问候消息
      addMessage(newConversation.id, {
        id: `msg_${Date.now()}`,
        conversationId: newConversation.id,
        senderType: 'relic',
        senderId: firstRelic.id,
        senderName: firstRelic.name,
        senderAvatar: firstRelic.avatar || '',
        type: 'text',
        content: `你好！我是${firstRelic.name}，很高兴认识你！还有什么文物小伙伴想一起聊天吗？`,
        timestamp: Date.now(),
      });

      // 如果有多个文物，添加系统消息
      if (result.members.length > 1) {
        result.members.slice(1).forEach((relic, index) => {
          addMessage(newConversation.id, {
            id: `msg_${Date.now()}_join_${index}`,
            conversationId: newConversation.id,
            senderType: 'system',
            type: 'system',
            systemType: 'join',
            content: `${relic.name} 加入了对话`,
            relicId: relic.id,
            relicName: relic.name,
            timestamp: Date.now() + index + 1,
          });
        });
      }

      setSelectedRelicIds([]);
      message.success('群聊创建成功！');
    } catch (error) {
      console.error('创建群聊失败:', error);
      message.error('创建群聊失败，请重试');
    } finally {
      setCreatingConversation(false);
    }
  };

  const handleDelete = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    Modal.confirm({
      title: '确认删除',
      content: '删除后无法恢复，确定要删除这个对话吗？',
      onOk: async () => {
        try {
          // 调用后端 API 删除会话
          await deleteSession(id);
        } catch (err) {
          console.error('删除会话失败:', err);
        }
        // 即使后端删除失败，也删除本地会话
        deleteConversation(id);
        deleteConversationMessages(id);
      },
    });
  };

  const formatTime = (timestamp: number) => {
    const date = new Date(timestamp);
    const now = new Date();
    if (date.toDateString() === now.toDateString()) {
      return date.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
      });
    }
    return date.toLocaleDateString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
    });
  };

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <Button
          type="primary"
          icon={<CameraOutlined />}
          onClick={() => setUploadModalVisible(true)}
          className={styles.uploadBtn}
        >
          识别文物
        </Button>
        <Input
          placeholder="搜索对话"
          prefix={<SearchOutlined />}
          value={searchKeyword}
          onChange={(e) => setSearchKeyword(e.target.value)}
          allowClear
          className={styles.search}
        />
      </div>

      {/* 已识别文物列表 */}
      {recognizedRelics.length > 0 && (
        <div className={`${styles.relicSection} ${relicListExpanded ? styles.expanded : ''}`}>
          <div className={styles.relicHeader} onClick={() => setRelicListExpanded(!relicListExpanded)}>
            <div className={styles.relicHeaderLeft}>
              <DownOutlined className={`${styles.collapseIcon} ${relicListExpanded ? '' : styles.rotated}`} />
              <span>已识别文物 ({recognizedRelics.length})</span>
            </div>
            <Button
              type="primary"
              size="small"
              icon={<PlusOutlined />}
              onClick={(e) => {
                e.stopPropagation();
                handleCreateConversation();
              }}
              disabled={selectedRelicIds.length === 0}
            >
              新建对话
            </Button>
          </div>
          {relicListExpanded && (
            <div className={styles.relicList}>
              {recognizedRelics.map((relic) => (
                <div key={relic.id} className={styles.relicItem}>
                  <Checkbox
                    checked={selectedRelicIds.includes(relic.id)}
                    onChange={() => handleToggleSelect(relic.id)}
                  />
                  <Avatar src={relic.avatar} size={32} className={styles.relicAvatar} />
                  <span className={styles.relicName}>{relic.name}</span>
                  <CloseOutlined
                    className={styles.relicRemove}
                    onClick={() => handleRemoveRelic(relic.id)}
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className={styles.list}>
        {filteredConversations.length === 0 ? (
          <div className={styles.empty}>
            <Empty description="暂无对话" />
            <p className={styles.guideText}>上传一张文物图片，了解它背后的故事~</p>
          </div>
        ) : (
          filteredConversations.map((conv) => (
            <div
              key={conv.id}
              className={`${styles.item} ${
                currentId === conv.id ? styles.active : ''
              }`}
              onClick={() => setCurrentConversation(conv.id)}
            >
              <img
                src={conv.coverImage}
                alt={conv.title}
                className={styles.avatar}
              />
              <div className={styles.content}>
                <div className={styles.title}>{conv.title}</div>
                <div className={styles.summary}>{conv.summary}</div>
              </div>
              <div className={styles.meta}>
                <span className={styles.time}>
                  {formatTime(conv.lastActiveTime)}
                </span>
                <DeleteOutlined
                  className={styles.delete}
                  onClick={(e) => handleDelete(e, conv.id)}
                />
              </div>
            </div>
          ))
        )}
      </div>

      <Modal
        title={null}
        open={uploadModalVisible}
        onCancel={() => !uploading && setUploadModalVisible(false)}
        footer={null}
        closable={!uploading}
        width={500}
        centered
      >
        <div className={styles.uploadModalContent}>
          <div className={styles.uploadIconWrapper}>
            <CameraOutlined className={styles.uploadIcon} />
          </div>
          <h3 className={styles.uploadTitle}>
            {uploading ? '正在辨识古物...' : '上传文物图片'}
          </h3>
          <p className={styles.uploadSubtitle}>
            {uploading ? '跨越千年的记忆正在苏醒' : '点击或拖拽图片到此处，支持 JPG、PNG 格式'}
          </p>

          {!uploading && (
            <Upload.Dragger
              accept="image/*"
              showUploadList={false}
              beforeUpload={(file) => {
                handleUpload(file);
                return false;
              }}
              className={styles.uploadDragger}
            >
              <div className={styles.uploadDraggerContent}>
                <UploadOutlined className={styles.uploadDraggerIcon} />
              </div>
            </Upload.Dragger>
          )}

          {uploading && (
            <div className={styles.uploadLoading}>
              <div className={styles.spinnerWrapper}>
                <div className={styles.spinnerOuter} />
                <div className={styles.spinnerInner} />
                <div className={styles.spinnerIcon}>
                  <CameraOutlined />
                </div>
              </div>
            </div>
          )}
        </div>
      </Modal>

      {/* 新建对话加载 Modal */}
      <Modal
        title={null}
        open={creatingConversation}
        footer={null}
        closable={false}
        width={500}
        centered
      >
        <div className={styles.uploadModalContent}>
          <div className={styles.uploadIconWrapper}>
            <TeamOutlined className={styles.uploadIcon} />
          </div>
          <h3 className={styles.uploadTitle}>正在创建群聊...</h3>
          <p className={styles.uploadSubtitle}>文物小伙伴们正在相互认识</p>
          <div className={styles.uploadLoading}>
            <div className={styles.spinnerWrapper}>
              <div className={styles.spinnerOuter} />
              <div className={styles.spinnerInner} />
              <div className={styles.spinnerIcon}>
                <TeamOutlined />
              </div>
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
