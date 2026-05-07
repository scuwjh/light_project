import axios from 'axios';
import { message } from 'antd';
import type {
  IdentifyResponse,
  SessionItem,
  CreateGroupRequest,
  CreateGroupResponse,
  AddMemberRequest,
  MentionOptionsResponse,
  Message,
  RelicBrief,
  MessageResponse,
  RelicMessage,
  RelicListResponse,
  RelicDetail,
} from '@/types';

const api = axios.create({
  baseURL: '/api', // 使用 Vite 代理，绕过 CORS
  timeout: 120000, // 识别接口可能需要较长时间（LLM处理），设置为2分钟
});

// 获取设备ID (简单实现)
export function getDeviceId(): string {
  let deviceId = localStorage.getItem('device_id');
  if (!deviceId) {
    deviceId = `device_${Date.now()}_${Math.random().toString(36).slice(2)}`;
    localStorage.setItem('device_id', deviceId);
  }
  return deviceId;
}

// 请求拦截器
api.interceptors.request.use(
  (config) => {
    // 添加设备ID到请求头
    config.headers['Device-ID'] = getDeviceId();
    return config;
  },
  (error) => Promise.reject(error)
);

// 响应拦截器
api.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const msg = error.response?.data?.message || '网络请求失败';
    message.error(msg);
    return Promise.reject(error);
  }
);

// ==================== 会话管理 (Session Lifecycle) ====================

/**
 * 将文件转换为 base64
 */
function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      // 移除 data:image/xxx;base64, 前缀
      const base64 = result.split(',')[1];
      resolve(base64);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

/**
 * 识别并开启单聊
 * POST /api/v1/sessions/identify
 * @param file 图片文件
 * @param enableSearch 是否启用联网搜索，默认 false
 */
export async function identifyRelic(file: File, enableSearch: boolean = false): Promise<IdentifyResponse> {
  const image_base64 = await fileToBase64(file);
  return api.post('/v1/sessions/identify', { image_base64, enable_search: enableSearch });
}

/**
 * 手动创建群聊（从已识别文物中选择）
 * POST /api/v1/sessions/manual_group
 */
export async function createGroupSession(data: CreateGroupRequest): Promise<CreateGroupResponse> {
  // 使用 manual_group 接口创建群聊
  return api.post('/v1/sessions/manual_group', data);
}

// ==================== 会话列表管理 (CRUD) ====================

/**
 * 获取聊天列表
 * GET /api/v1/sessions
 */
export async function getSessions(): Promise<SessionItem[]> {
  return api.get('/v1/sessions');
}

/**
 * 获取历史聊天记录
 * GET /api/v1/sessions/{session_id}/messages
 */
export async function getSessionMessages(sessionId: string): Promise<Message[]> {
  const response: MessageResponse[] = await api.get(`/v1/sessions/${sessionId}/messages`);
  // 转换后端消息格式为前端格式
  return response
    .filter(msg => msg.message_type === 'chat') // 只显示聊天消息
    .map((msg) => {
      // 判断是否为用户消息：
      // 1. 如果 sender_type 字段存在且为 'user'，则是用户消息
      // 2. 如果 sender_id 为空或 'user'，则是用户消息
      // 3. 否则是文物消息
      const isUserMessage = msg.sender_type === 'user' ||
        !msg.sender_id ||
        msg.sender_id === 'user' ||
        msg.sender_id === '';

      if (isUserMessage) {
        return {
          id: msg.message_id,
          conversationId: sessionId,
          timestamp: new Date(msg.created_at).getTime(),
          senderType: 'user' as const,
          type: 'text' as const,
          content: msg.content,
        };
      } else {
        // 文物消息
        return {
          id: msg.message_id,
          conversationId: sessionId,
          timestamp: new Date(msg.created_at).getTime(),
          senderType: 'relic' as const,
          senderId: msg.sender_id,
          senderName: msg.sender_name,
          senderAvatar: '', // 后端不返回头像，需要从会话成员中获取
          type: 'text' as const,
          content: msg.content,
        };
      }
    });
}

/**
 * 删除会话
 * DELETE /api/v1/sessions/{session_id}
 */
export async function deleteSession(sessionId: string): Promise<void> {
  return api.delete(`/v1/sessions/${sessionId}`);
}

// ==================== 群聊成员管理 ====================

/**
 * 向现有群聊添加文物
 * POST /api/v1/sessions/{session_id}/members
 */
export async function addSessionMember(sessionId: string, data: AddMemberRequest): Promise<void> {
  return api.post(`/v1/sessions/${sessionId}/members`, data);
}

// 创建一个静默的 axios 实例，不显示全局错误提示
const silentApi = axios.create({
  baseURL: '/api',
  timeout: 120000,
});
silentApi.interceptors.request.use((config) => {
  config.headers['Device-ID'] = getDeviceId();
  return config;
});
silentApi.interceptors.response.use((response) => response.data, (error) => Promise.reject(error));

/**
 * 响应文物邀请
 * POST /api/v1/sessions/{session_id}/invitations/{invitation_id}/respond
 */
export async function respondToInvitation(
  sessionId: string,
  invitationId: string,
  action: 'accept' | 'reject'
): Promise<{ success: boolean; action: string; new_member?: { relic_id: string; relic_name: string } }> {
  return silentApi.post(`/v1/sessions/${sessionId}/invitations/${invitationId}/respond`, { action });
}

/**
 * 获取 @ 候选列表
 * GET /api/v1/sessions/{session_id}/mention_options
 */
export async function getMentionOptions(sessionId: string): Promise<MentionOptionsResponse> {
  return api.get(`/v1/sessions/${sessionId}/mention_options`);
}

/**
 * 获取文物列表（包含所有文物和已识别文物）
 * GET /api/v1/sessions/relics
 */
export async function getRelicList(): Promise<RelicListResponse> {
  return api.get('/v1/sessions/relics');
}

/**
 * 获取文物详情
 * GET /api/v1/sessions/relics/{relic_id}
 */
export async function getRelicDetailById(relicId: string): Promise<RelicDetail> {
  const data = await api.get(`/v1/sessions/relics/${relicId}`);
  // 映射后端字段到前端类型
  return {
    id: data.relic_id,
    relic_id: data.relic_id,
    name: data.name,
    avatar: data.avatar,
    personality: data.personality,
    topics: data.topics,
    keywords: data.keywords,
    life_snapshot_url: data.life_snapshot_url,
    identify_title: data.identify_title,
    identify_subtitle: data.identify_subtitle,
    identify_epoch: data.identify_epoch,
    identify_location: data.identify_location,
    identify_extended_info: data.identify_extended_info,
    identify_info: data.identify_info,
    description: data.identify_info || data.identify_extended_info,
  };
}

// ==================== 兼容旧接口 (逐步废弃) ====================

/** @deprecated 使用 identifyRelic 代替 */
export async function recognizeRelic(file: File) {
  const result = await identifyRelic(file);
  return {
    relicId: result.relic_info.id,
    relicName: result.relic_info.name,
    relicAvatar: result.relic_info.avatar,
    title: `与${result.relic_info.name}的对话`,
    summary: result.first_message.slice(0, 20),
    greeting: result.first_message,
    sessionId: result.session_id,
  };
}

/**
 * 获取推荐文物列表
 */
export async function getRecommendedRelics(): Promise<RelicBrief[]> {
  // TODO: 后端暂无此接口，暂返回空数组
  return [];
}

/**
 * 获取文物详情
 */
export async function getRelicDetail(id: string) {
  // TODO: 后端暂无此接口，暂返回空对象
  return {
    id,
    name: '',
    avatar: '',
    dynasty: '',
    origin: '',
    museum: '',
    description: '',
    images: [],
    signature: '',
  };
}
