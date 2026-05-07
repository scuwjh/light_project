import { useCallback, useRef, useEffect } from 'react';
import { message } from 'antd';
import { useMessageStore } from '@/stores/messageStore';
import { useConversationStore } from '@/stores/conversationStore';
import { useRelicStore } from '@/stores/relicStore';
import { wsService, type WSConnectionStatus } from '@/services/websocket';
import type { Message, RelicMessage, WSServerMessageData, WSServerSuggestData, WSServerInvitationData, WSServerStatusEventData, WSServerDispatchDecisionData, EventCardMessage } from '@/types';

interface UseStreamMessageReturn {
  sendMessage: (content: string, mentionedRelics?: string[]) => void;
  stopStreaming: () => void;
  isStreaming: boolean;
  connectionStatus: WSConnectionStatus;
}

export function useStreamMessage(): UseStreamMessageReturn {
  const currentId = useConversationStore((s) => s.currentId);
  const updateLastActive = useConversationStore((s) => s.updateLastActive);
  const addMessage = useMessageStore((s) => s.addMessage);
  const updateStreamingContent = useMessageStore((s) => s.updateStreamingContent);
  const finishStreaming = useMessageStore((s) => s.finishStreaming);
  const setStreaming = useMessageStore((s) => s.setStreaming);
  const isStreaming = useMessageStore((s) => s.isStreaming);
  const getRelic = useRelicStore((s) => s.getRelic);

  const currentMessageIdRef = useRef<string | null>(null);
  const connectionStatusRef = useRef<WSConnectionStatus>('disconnected');
  const currentIdRef = useRef<string | null>(null);
  // 记录当前正在等待其第一条消息的被邀请文物ID
  const pendingInvitedRelicRef = useRef<string | null>(null);

  // 保持 currentId 的最新引用
  useEffect(() => {
    currentIdRef.current = currentId;
  }, [currentId]);

  // 监听邀请 accepted 事件，记录被邀请的文物
  useEffect(() => {
    const handler = (e: CustomEvent<{ relicId: string }>) => {
      console.log('[useStreamMessage] 收到邀请 accepted 事件:', e.detail);
      pendingInvitedRelicRef.current = e.detail.relicId;
    };
    window.addEventListener('relic-invitation-accepted', handler as EventListener);
    return () => window.removeEventListener('relic-invitation-accepted', handler as EventListener);
  }, []);

  // 连接 WebSocket
  useEffect(() => {
    if (!currentId) return;

    wsService.connect(currentId, {
      onMessage: (msg: WSServerMessageData) => {
        const { data } = msg;
        const convId = currentIdRef.current;

        if (!convId) return;

        // 使用后端提供的 message_id
        const messageId = data.message_id;

        // 如果有待关闭的邀请弹窗，收到任何消息都立即关闭
        if (pendingInvitedRelicRef.current) {
          console.log('[useStreamMessage] 收到消息，关闭邀请弹窗, sender_id:', data.sender_id);
          window.dispatchEvent(new CustomEvent('dismiss-invitation-modal'));
          pendingInvitedRelicRef.current = null;
        }

        if (!currentMessageIdRef.current || currentMessageIdRef.current !== messageId) {
          // 创建新消息（新的 message_id 或第一次收到）
          const relicMessage: RelicMessage = {
            id: messageId,
            conversationId: convId,
            senderType: 'relic',
            senderId: data.sender_id,
            senderName: data.sender_name || data.sender_id,
            senderAvatar: '', // 从 relicStore 获取
            type: 'text',
            content: data.content,
            timestamp: Date.now(),
            isStreaming: !data.is_final,
          };
          currentMessageIdRef.current = messageId;
          addMessage(convId, relicMessage);

          if (!data.is_final) {
            setStreaming(messageId);
          }
        } else {
          // 更新内容（相同的 message_id）
          updateStreamingContent(currentMessageIdRef.current, data.content);
        }

        // 消息结束
        if (data.is_final) {
          if (currentMessageIdRef.current) {
            finishStreaming(currentMessageIdRef.current);
          }
          currentMessageIdRef.current = null;
        }
      },

      onSuggest: (msg: WSServerSuggestData) => {
        const { data } = msg;
        window.dispatchEvent(
          new CustomEvent('relic-invite', {
            detail: {
              relicId: data.relic_id,
              relicName: data.relic_name,
              relicAvatar: '',
              reason: data.reason,
            },
          })
        );
      },

      onInvitation: (msg: WSServerInvitationData) => {
        window.dispatchEvent(
          new CustomEvent('relic-invitation', { detail: msg.data })
        );
      },

      onStatusEvent: (msg: WSServerStatusEventData) => {
        const convId = currentIdRef.current;
        if (!convId) return;
        const { relic_id, event } = msg.data;
        if (event !== 'typing') return;
        const relicName = getRelic(relic_id)?.name || relic_id;
        const card: EventCardMessage = {
          id: `event_typing_${relic_id}_${Date.now()}`,
          conversationId: convId,
          timestamp: Date.now(),
          senderType: 'event',
          type: 'event',
          eventType: 'status_typing',
          relicId: relic_id,
          relicName,
        };
        addMessage(convId, card);
      },

      onDispatchDecision: (msg: WSServerDispatchDecisionData) => {
        const convId = currentIdRef.current;
        if (!convId) return;
        const { target_id, confidence, reason, mode } = msg.data;

        if (mode === 'none' || !target_id) {
          // 显示暂停发言卡片
          const card: EventCardMessage = {
            id: `event_dispatch_none_${Date.now()}`,
            conversationId: convId,
            timestamp: Date.now(),
            senderType: 'event',
            type: 'event',
            eventType: 'dispatch_decision',
            targetId: null,
            targetName: null,
            confidence,
            reason,
          };
          addMessage(convId, card);
          return;
        }

        const relicName = getRelic(target_id)?.name || target_id;
        const card: EventCardMessage = {
          id: `event_dispatch_${target_id}_${Date.now()}`,
          conversationId: convId,
          timestamp: Date.now(),
          senderType: 'event',
          type: 'event',
          eventType: 'dispatch_decision',
          targetId: target_id,
          targetName: relicName,
          confidence,
          reason,
        };
        addMessage(convId, card);
      },

      onToolResult: (msg) => {
        console.log('Tool result:', msg);
      },

      onStatus: (msg) => {
        console.log('Status:', msg);
      },

      onStatusChange: (status) => {
        connectionStatusRef.current = status;
        // 移除连接错误的提示信息
      },

      onError: (error) => {
        console.error('WebSocket error:', error);
        // 移除连接出错的提示信息
      },
    });

    return () => {
      wsService.disconnect();
    };
  }, [currentId]); // 只依赖 currentId，避免频繁重连

  const sendMessage = useCallback(
    (content: string, mentionedRelics?: string[]) => {
      if (!currentId || isStreaming) return;

      // 添加用户消息
      const userMessage: Message = {
        id: `msg_user_${Date.now()}`,
        conversationId: currentId,
        senderType: 'user',
        type: 'text',
        content,
        mentionedRelics,
        timestamp: Date.now(),
      };
      addMessage(currentId, userMessage);
      updateLastActive(currentId);

      // 重置状态
      currentMessageIdRef.current = null;

      // 发送 WebSocket 消息
      wsService.send(content);
    },
    [currentId, isStreaming, addMessage, updateLastActive]
  );

  const stopStreaming = useCallback(() => {
    if (currentMessageIdRef.current) {
      finishStreaming(currentMessageIdRef.current);
      currentMessageIdRef.current = null;
    }
  }, [finishStreaming]);

  return {
    sendMessage,
    stopStreaming,
    isStreaming,
    connectionStatus: connectionStatusRef.current,
  };
}
