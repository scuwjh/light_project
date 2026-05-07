import { useCallback, useRef, useEffect } from 'react';
import { message } from 'antd';
import { useMessageStore } from '@/stores/messageStore';
import { useConversationStore } from '@/stores/conversationStore';
import { wsService, type WSConnectionStatus } from '@/services/websocket';
import type { Message, RelicMessage, WSServerMessageData, WSServerSuggestData } from '@/types';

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
  const streamingMessageIds = useMessageStore((s) => s.streamingMessageIds);
  const isStreaming = streamingMessageIds.length > 0;

  // 使用 Map 来跟踪每个消息的前端 ID（key: 后端 message_id, value: 前端 messageId）
  const messageIdMapRef = useRef<Map<string, string>>(new Map());
  const connectionStatusRef = useRef<WSConnectionStatus>('disconnected');
  const currentIdRef = useRef<string | null>(null);

  // 保持 currentId 的最新引用
  useEffect(() => {
    currentIdRef.current = currentId;
  }, [currentId]);

  // 连接 WebSocket
  useEffect(() => {
    if (!currentId) return;

    wsService.connect(currentId, {
      onMessage: (msg: WSServerMessageData) => {
        const { data } = msg;
        const convId = currentIdRef.current;

        console.log('[useStreamMessage] onMessage called:', { data, convId });

        if (!convId) return;

        // 使用后端的 message_id 作为唯一标识
        const backendMessageId = data.message_id || `fallback_${data.sender_id}_${Date.now()}`;
        const senderId = data.sender_id;
        const existingFrontendId = messageIdMapRef.current.get(backendMessageId);

        if (!existingFrontendId) {
          // 创建新消息
          const frontendMessageId = `msg_${backendMessageId}`;
          const relicMessage: RelicMessage = {
            id: frontendMessageId,
            conversationId: convId,
            senderType: 'relic',
            senderId: senderId,
            senderName: data.sender_name || senderId,
            senderAvatar: '', // 从 relicStore 获取
            type: 'text',
            content: data.content,
            timestamp: Date.now(),
            isStreaming: !data.is_final,
          };
          messageIdMapRef.current.set(backendMessageId, frontendMessageId);
          addMessage(convId, relicMessage);
          if (!data.is_final) {
            setStreaming(frontendMessageId);
          }
        } else {
          // 更新已有消息的内容
          updateStreamingContent(existingFrontendId, data.content);
        }

        // 消息结束
        if (data.is_final) {
          const frontendId = existingFrontendId || messageIdMapRef.current.get(backendMessageId);
          if (frontendId) {
            finishStreaming(frontendId);
          }
          messageIdMapRef.current.delete(backendMessageId);
        }
      },

      onSuggest: (msg: WSServerSuggestData) => {
        const { data } = msg;
        // 触发邀请弹窗
        window.dispatchEvent(
          new CustomEvent('relic-invite', {
            detail: {
              relicId: data.relic_id,
              relicName: data.relic_name,
              relicAvatar: '', // 从 relicStore 获取
              reason: data.reason,
            },
          })
        );
      },

      onToolResult: (msg) => {
        console.log('Tool result:', msg);
      },

      onStatus: (msg) => {
        console.log('Status:', msg);
      },

      onStatusChange: (status) => {
        connectionStatusRef.current = status;
        if (status === 'error') {
          message.error('连接断开，正在重连...');
        }
      },

      onError: (error) => {
        console.error('WebSocket error:', error);
        message.error('连接出错');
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

      // 重置状态 - 清空所有消息跟踪
      messageIdMapRef.current.clear();

      // 发送 WebSocket 消息
      wsService.send(content);
    },
    [currentId, isStreaming, addMessage, updateLastActive]
  );

  const stopStreaming = useCallback(() => {
    // 停止所有正在流式传输的消息
    messageIdMapRef.current.forEach((frontendMessageId) => {
      finishStreaming(frontendMessageId);
    });
    messageIdMapRef.current.clear();
  }, [finishStreaming]);

  return {
    sendMessage,
    stopStreaming,
    isStreaming,
    connectionStatus: connectionStatusRef.current,
  };
}
