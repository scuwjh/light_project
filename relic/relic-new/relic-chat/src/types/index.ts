// ==================== 基础类型 ====================

export type MessageType = 'text' | 'image' | 'audio' | 'video' | 'system';
export type SenderType = 'user' | 'relic';
export type SystemMessageType = 'join' | 'leave' | 'limit_reached';
export type EventCardType = 'dispatch_decision' | 'status_typing';
export type SessionType = 'single' | 'group';

// ==================== 文物相关 ====================

export interface RelicInfo {
  id: string;
  name: string;
  avatar: string | null;
  description?: string;
}

export interface RelicDetail {
  id: string;
  relic_id: string;
  name: string;
  avatar: string | null;
  personality?: string;       // 文物性格
  topics?: string[];           // 话题
  keywords?: string[];         // 关键词
  life_snapshot_url?: string; // 生活快照图
  identify_title?: string;    // 识别标题
  identify_subtitle?: string; // 识别副标题
  identify_epoch?: string;     // 时代
  identify_location?: string; // 出土地/来源
  identify_extended_info?: string; // 扩展信息
  identify_info?: string;      // 识别信息
  description?: string;        // 描述（备用字段）
}

export interface RelicBrief {
  id: string;
  name: string;
  avatar: string;
  subtitle?: string;
}

// ==================== 会话相关 (匹配后端接口) ====================

// GET /api/v1/sessions 返回的会话列表项
export interface SessionItem {
  session_id: string;
  type: SessionType;
  title: string;
  last_message: string | null;
  updated_at: string;
  relics: RelicInfo[];
}

// POST /api/v1/sessions/identify 返回
export interface IdentifyResponse {
  session_id: string;
  relic_info: RelicInfo;
  first_message: string;
  identify_title?: string;
  identify_subtitle?: string;
  identify_info?: string;
}

// POST /api/v1/sessions/group 请求体
export interface CreateGroupRequest {
  source_session_id?: string;
  relic_ids: string[];
  topic?: string;
  init_context?: string;
}

// POST /api/v1/sessions/group 返回
export interface CreateGroupResponse {
  session_id: string;
  topic: string;
  members: RelicInfo[];
}

// POST /api/v1/sessions/{session_id}/members 请求体
export interface AddMemberRequest {
  relic_id: string;
}

// GET /api/v1/sessions/{session_id}/mention_options 返回
export interface MentionOptionsResponse {
  relics: Array<{
    relic_id: string;
    name: string;
    avatar: string | null;
    description: string;
  }>;
  tools: Array<{
    tool_id: string;
    name: string;
    command: string;
    description: string;
    example: string;
  }>;
}

// GET /api/v1/sessions/relics 返回
export interface RelicListResponse {
  all_relics: RelicInfo[];
  identified_relics: RelicInfo[];
}

// GET /api/v1/sessions/{session_id}/messages 返回的消息项
export interface MessageResponse {
  message_id: string;
  sender_id: string;
  sender_name: string;
  sender_type: 'user' | 'relic'; // 区分用户消息和文物消息
  content: string;
  message_type: string;
  created_at: string;
}

// ==================== 消息相关 ====================

export interface BaseMessage {
  id: string;
  conversationId: string;
  timestamp: number;
}

export interface UserMessage extends BaseMessage {
  senderType: 'user';
  type: Exclude<MessageType, 'system'>;
  content: string;
  mentionedRelics?: string[];
}

export interface RelicMessage extends BaseMessage {
  senderType: 'relic';
  senderId: string;
  senderName: string;
  senderAvatar: string;
  type: Exclude<MessageType, 'system'>;
  content: string;
  isStreaming?: boolean;
}

export interface SystemMessage extends BaseMessage {
  senderType: 'system';
  type: 'system';
  systemType: SystemMessageType;
  content: string;
  relicId?: string;
  relicName?: string;
}

export interface EventCardMessage extends BaseMessage {
  senderType: 'event';
  type: 'event';
  eventType: EventCardType;
  relicId?: string;
  relicName?: string;
  targetId?: string;
  targetName?: string;
  confidence?: number;
  reason?: string;
}

export type Message = UserMessage | RelicMessage | SystemMessage | EventCardMessage;

// ==================== 组件 Props ====================

export interface MentionOption {
  id: string;
  name: string;
  avatar: string;
  type: 'relic' | 'tool';
  command?: string;
  description?: string;
}

// ==================== WebSocket 相关 (匹配后端协议) ====================

// WebSocket 基础消息格式
export interface WSBaseMessage {
  type: string;
  data: Record<string, unknown>;
}

// 客户端发送消息类型 (C2S)
export interface WSMentionPayload {
  type: 'relic' | 'tool';
  target_id: string;
}

export interface WSClientChatMessage {
  type: 'chat';
  data: {
    content: string;
    mentions?: WSMentionPayload;
    reply_to?: string;
  };
}

// 服务端推送消息类型 (S2C)
export interface WSServerChatStreamData {
  type: 'chat_stream';
  data: {
    message_id: string;
    relic_id: string;
    content_delta: string;
    is_final: boolean;
  };
}

export interface WSServerStatusEventData {
  type: 'status';
  data: {
    event: string;
    relic_id: string;
  };
}

export interface WSServerToolResponseData {
  type: 'tool_response';
  data: {
    tool_id: string;
    status: 'processing' | 'success' | 'error';
    message?: string;
    result?: Record<string, string>;
  };
}

export interface WSServerSuggestData {
  type: 'suggest';
  data: {
    relic_id: string;
    relic_name: string;
    reason: string;
  };
}

export interface WSServerErrorData {
  type: 'error';
  data: {
    code: string;
    message: string;
  };
}

export interface WSServerDispatchDecisionData {
  type: 'dispatch_decision';
  data: {
    mode: string;
    target_id: string | null;
    confidence: number;
    reason: string;
    continuous_turns?: number;
    trigger?: string;
  };
}

export interface WSServerInvitationData {
  type: 'invitation';
  data: {
    invitation_id: string;
    inviter_id: string;
    inviter_name: string;
    target_relic_name: string;
    reason: string;
  };
}

export type WSServerMessage =
  | WSServerChatStreamData
  | WSServerStatusEventData
  | WSServerToolResponseData
  | WSServerSuggestData
  | WSServerErrorData
  | WSServerInvitationData
  | WSServerDispatchDecisionData;

// 兼容旧类型 (用于 mock 和 hook)
export interface WSServerMessageData {
  type: 'message';
  session_id: string;
  data: {
    message_id: string; // 后端提供的消息ID
    sender_id: string;
    sender_name: string;
    content: string;
    is_final: boolean;
    extra?: Record<string, unknown>;
  };
}

export interface WSServerToolResultData {
  type: 'tool_result';
  session_id: string;
  data: {
    tool_id: string;
    image_url?: string;
    caption?: string;
  };
}

export interface WSServerStatusData {
  type: 'status';
  session_id: string;
  data: {
    content: string;
  };
}

// ==================== 兼容旧类型 (逐步废弃) ====================

/** @deprecated 使用 SessionItem 代替 */
export interface ConversationItem {
  id: string;
  title: string;
  summary: string;
  coverImage: string;
  lastActiveTime: number;
  relicIds: string[];
}

/** @deprecated 使用 IdentifyResponse 代替 */
export interface RecognizeResponse {
  relicId: string;
  relicName: string;
  relicAvatar: string;
  title: string;
  summary: string;
  greeting: string;
}

export interface SendMessageRequest {
  conversationId: string;
  content: string;
  type: MessageType;
  mentionedRelics?: string[];
}

export interface StreamChunk {
  type: 'content' | 'invite' | 'done' | 'switch';
  senderId?: string;
  senderName?: string;
  senderAvatar?: string;
  content?: string;
  inviteRelic?: {
    relicId: string;
    relicName: string;
    relicAvatar: string;
    reason: string;
  };
}
