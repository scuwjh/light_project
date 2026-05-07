import { getDeviceId } from './api';
import type {
  WSServerMessage,
  WSServerMessageData,
  WSServerSuggestData,
  WSServerToolResultData,
  WSServerStatusData,
  WSClientChatMessage,
  WSServerChatStreamData,
  WSServerStatusEventData,
  WSServerToolResponseData,
  WSServerErrorData,
  WSServerInvitationData,
  WSServerDispatchDecisionData,
} from '@/types';

// 获取 WebSocket URL，使用相对路径通过 Vite 代理
function getWsBaseUrl(): string {
  // 使用相对路径，根据当前页面协议自动选择 ws 或 wss
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}`;
}


export type WSConnectionStatus = 'connecting' | 'connected' | 'disconnected' | 'error';

// 回调接口 - 支持新旧两种格式
export interface WSCallbacks {
  // 新格式回调
  onChatStream?: (data: WSServerChatStreamData) => void;
  onStatusEvent?: (data: WSServerStatusEventData) => void;
  onToolResponse?: (data: WSServerToolResponseData) => void;
  onInvitation?: (data: WSServerInvitationData) => void;
  onDispatchDecision?: (data: WSServerDispatchDecisionData) => void;
  // 旧格式回调 (用于 mock 和兼容)
  onMessage: (data: WSServerMessageData) => void;
  onSuggest: (data: WSServerSuggestData) => void;
  onToolResult: (data: WSServerToolResultData) => void;
  onStatus: (data: WSServerStatusData) => void;
  onStatusChange: (status: WSConnectionStatus) => void;
  onError: (error: Error) => void;
}

// 用于累积流式消息的缓存
interface StreamingMessage {
  messageId: string;
  relicId: string;
  content: string;
}

class WebSocketService {
  private ws: WebSocket | null = null;
  private sessionId: string | null = null;
  private callbacks: Partial<WSCallbacks> = {};
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 1000;
  private messageQueue: WSClientChatMessage[] = [];
  private streamingMessages: Map<string, StreamingMessage> = new Map();

  connect(sessionId: string, callbacks: Partial<WSCallbacks>): void {
    this.sessionId = sessionId;
    this.callbacks = callbacks;

    this.callbacks.onStatusChange?.('connecting');

    const deviceId = getDeviceId();
    const wsBaseUrl = getWsBaseUrl();
    const url = `${wsBaseUrl}/ws/chat/${sessionId}?device_id=${deviceId}`;
    console.log('[WS] Connecting to:', url);

    try {
      this.ws = new WebSocket(url);
      this.setupEventHandlers();
    } catch (error) {
      this.callbacks.onError?.(error as Error);
      this.callbacks.onStatusChange?.('error');
    }
  }

  private setupEventHandlers(): void {
    if (!this.ws) return;

    this.ws.onopen = () => {
      this.reconnectAttempts = 0;
      this.callbacks.onStatusChange?.('connected');
      this.flushMessageQueue();
    };

    this.ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        console.log('[WS] Received message:', message);
        this.handleMessage(message);
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    };

    this.ws.onerror = (event) => {
      console.error('WebSocket error:', event);
      this.callbacks.onError?.(new Error('WebSocket connection error'));
      this.callbacks.onStatusChange?.('error');
    };

    this.ws.onclose = () => {
      this.callbacks.onStatusChange?.('disconnected');
      this.attemptReconnect();
    };
  }

  private handleMessage(message: WSServerMessage): void {
    switch (message.type) {
      case 'chat_stream':
        this.handleChatStream(message as WSServerChatStreamData);
        break;
      case 'status':
        if ('event' in message.data) {
          // 新格式 status event
          this.callbacks.onStatusEvent?.(message as WSServerStatusEventData);
        } else {
          // 旧格式 status
          this.callbacks.onStatus?.(message as unknown as WSServerStatusData);
        }
        break;
      case 'tool_response':
        this.callbacks.onToolResponse?.(message as WSServerToolResponseData);
        break;
      case 'invitation':
        this.callbacks.onInvitation?.(message as WSServerInvitationData);
        break;
      case 'dispatch_decision':
        this.callbacks.onDispatchDecision?.(message as WSServerDispatchDecisionData);
        break;
      case 'suggest':
        this.callbacks.onSuggest?.(message as WSServerSuggestData);
        break;
      case 'error':
        const errorData = message as WSServerErrorData;
        this.callbacks.onError?.(new Error(errorData.data.message));
        break;
      // 兼容旧格式
      case 'message':
        this.callbacks.onMessage?.(message as unknown as WSServerMessageData);
        break;
      case 'tool_result':
        this.callbacks.onToolResult?.(message as unknown as WSServerToolResultData);
        break;
    }
  }

  // 处理流式消息，累积 content_delta 并转换为旧格式回调
  private handleChatStream(message: WSServerChatStreamData): void {
    const { message_id, relic_id, content_delta, is_final } = message.data;

    // 获取或创建流式消息缓存
    let streaming = this.streamingMessages.get(message_id);
    if (!streaming) {
      streaming = { messageId: message_id, relicId: relic_id, content: '' };
      this.streamingMessages.set(message_id, streaming);
    }

    // 累积内容
    streaming.content += content_delta;

    // 调用新格式回调
    this.callbacks.onChatStream?.(message);

    // 转换为旧格式回调 (兼容现有 hook)
    this.callbacks.onMessage?.({
      type: 'message',
      session_id: this.sessionId || '',
      data: {
        message_id, // 传递后端提供的消息ID
        sender_id: relic_id,
        sender_name: '', // 后端不返回 name，需要从其他地方获取
        content: streaming.content,
        is_final,
      },
    });

    // 清理已完成的流式消息
    if (is_final) {
      this.streamingMessages.delete(message_id);
    }
  }

  private attemptReconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      this.callbacks.onError?.(new Error('Max reconnection attempts reached'));
      return;
    }

    this.reconnectAttempts++;
    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);

    setTimeout(() => {
      if (this.sessionId) {
        this.connect(this.sessionId, this.callbacks);
      }
    }, delay);
  }

  private flushMessageQueue(): void {
    while (this.messageQueue.length > 0) {
      const message = this.messageQueue.shift();
      if (message) {
        this.sendRaw(message);
      }
    }
  }

  private sendRaw(message: WSClientChatMessage): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    } else {
      this.messageQueue.push(message);
    }
  }

  send(content: string, mentions?: { type: 'relic' | 'tool'; target_id: string }): void {
    if (!this.sessionId) return;

    const message: WSClientChatMessage = {
      type: 'chat',
      data: {
        content,
        mentions,
      },
    };

    this.sendRaw(message);
  }

  disconnect(): void {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.sessionId = null;
    this.messageQueue = [];
    this.streamingMessages.clear();
  }

  getStatus(): WSConnectionStatus {
    if (!this.ws) return 'disconnected';
    switch (this.ws.readyState) {
      case WebSocket.CONNECTING:
        return 'connecting';
      case WebSocket.OPEN:
        return 'connected';
      default:
        return 'disconnected';
    }
  }

  getSessionId(): string | null {
    return this.sessionId;
  }
}

export const wsService = new WebSocketService();
