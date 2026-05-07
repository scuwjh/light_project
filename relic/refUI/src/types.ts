export interface Relic {
  id: string;
  name: string;
  period: string;
  location: string;
  description: string;
  signature: string;
  images: string[];
  avatar: string;
  status: 'active' | 'inactive';
  personality: string;
  personalityTag: 'imperial' | 'tech' | 'storyteller';
  relatedRelicId?: string;
}

export interface Message {
  id: string;
  senderId: string; // 'user', 'system', or relic.id
  senderName: string;
  content: string;
  type: 'text' | 'image' | 'system' | 'creative_invite' | 'relic_invite';
  timestamp: number;
  targetId?: string; // For @ mentions
}

export const MOCK_RELICS: Record<string, Relic> = {
  'goujian-sword': {
    id: 'goujian-sword',
    name: '越王勾践剑',
    period: '春秋晚期',
    location: '湖北省博物馆',
    description: '剑身满布黑色菱形几何花纹，正面近格处有“越王勾践，自作用剑”八字鸟篆铭文。历经两千四百年，依然锋利如初。',
    signature: '历经两千四百年，本王依然锋利如初。',
    images: [
      'https://picsum.photos/seed/sword1/800/600',
      'https://picsum.photos/seed/sword2/800/600'
    ],
    avatar: 'https://picsum.photos/seed/sword-avatar/100/100',
    status: 'active',
    personality: '孤傲、自信、且带有王者之气的剑灵。',
    personalityTag: 'imperial',
    relatedRelicId: 'fuchai-spear'
  },
  'fuchai-spear': {
    id: 'fuchai-spear',
    name: '吴王夫差矛',
    period: '春秋晚期',
    location: '湖北省博物馆',
    description: '吴王夫差自用青铜矛，与越王勾践剑齐名，体现了吴越争霸的历史。',
    signature: '孤之锋芒，亦可与勾践一争高下。',
    images: [
      'https://picsum.photos/seed/spear1/800/600'
    ],
    avatar: 'https://picsum.photos/seed/spear-avatar/100/100',
    status: 'inactive',
    personality: '刚烈、好战、不甘示弱的将领之魂。',
    personalityTag: 'tech',
    relatedRelicId: 'goujian-sword'
  },
  'zeng-bells': {
    id: 'zeng-bells',
    name: '曾侯乙编钟',
    period: '战国早期',
    location: '湖北省博物馆',
    description: '中国战国早期的大型礼乐重器，全套编钟共六十五件，音域宽广，音色优美。',
    signature: '钟声响起，便是礼乐之巅。',
    images: [
      'https://picsum.photos/seed/bells1/800/600'
    ],
    avatar: 'https://picsum.photos/seed/bells-avatar/100/100',
    status: 'inactive',
    personality: '博学、优雅、见多识广的宫廷乐师。',
    personalityTag: 'storyteller'
  }
};
