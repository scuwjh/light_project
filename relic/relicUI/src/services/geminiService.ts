import { GoogleGenAI, Type, Modality } from "@google/genai";

// 延迟初始化，只在API调用时创建
let ai: GoogleGenAI | null = null;

function getAI() {
  if (!ai) {
    const apiKey = process.env.GEMINI_API_KEY || "";
    if (!apiKey || apiKey === "demo_key_for_testing") {
      // 返回一个mock对象
      return null;
    }
    ai = new GoogleGenAI({ apiKey });
  }
  return ai;
}

export interface Relic {
  id: string;
  name: string;
  dynasty: string;
  location: string;
  description: string;
  personality: string;
  avatar: string;
  signature: string;
  details: string[];
}

export const RELICS: Record<string, Relic> = {
  "yxgjj": {
    id: "yxgjj",
    name: "越王勾践剑",
    dynasty: "春秋晚期",
    location: "湖北省博物馆镇馆之宝",
    description: "被誉为“天下第一剑”，千年不锈，锋利无比。",
    personality: "孤傲而睿智的剑客，言语简练，对铸造工艺极度自信。",
    avatar: "https://picsum.photos/seed/sword/200/200",
    signature: "历经两千四百年，本王依然锋利如初。",
    details: [
      "https://picsum.photos/seed/sword-detail1/800/600",
      "https://picsum.photos/seed/sword-detail2/800/600",
      "https://picsum.photos/seed/sword-detail3/800/600"
    ]
  },
  "fhsn": {
    id: "fhsn",
    name: "凤鸟纹爵",
    dynasty: "商代",
    location: "故宫博物院藏",
    description: "精美的青铜酒器，纹饰华丽。",
    personality: "优雅的贵族，谈吐不凡，喜欢讨论古代的礼乐制度。",
    avatar: "https://picsum.photos/seed/bronze/200/200",
    signature: "礼乐之邦，爵位之尊，尽在这一尊青铜之中。",
    details: [
      "https://picsum.photos/seed/bronze-detail1/800/600",
      "https://picsum.photos/seed/bronze-detail2/800/600"
    ]
  }
};

export async function identifyRelic(base64Image: string) {
  const gemini = getAI();
  if (!gemini) {
    // Mock mode - return default relic
    return "越王勾践剑";
  }
  const model = "gemini-3-flash-preview";
  const response = await gemini.models.generateContent({
    model,
    contents: [
      {
        parts: [
          { inlineData: { data: base64Image.split(',')[1], mimeType: "image/jpeg" } },
          { text: "识别这张图片中的文物。如果是著名的中国文物，请返回其名称。如果无法确定，请返回最接近的可能名称。请只返回名称，不要有其他文字。" }
        ]
      }
    ]
  });
  return response.text?.trim() || "未知文物";
}

export async function generateRelicResponse(
  relic: Relic,
  history: { role: 'user' | 'model', parts: { text: string }[] }[],
  userMessage: string,
  otherRelicsInChat: Relic[] = []
) {
  const gemini = getAI();
  if (!gemini) {
    // Mock mode
    return relic.signature;
  }

  const model = "gemini-3.1-pro-preview";

  const systemInstruction = `你现在是文物"${relic.name}"（${relic.dynasty}）。
你的性格：${relic.personality}。
你的背景：${relic.description}。

任务：
1. 以文物的身份与用户交流，语气要符合你的性格。
2. 讲解你的历史背景、工艺细节、典故等。
3. 如果当前是群聊（当前群内还有：${otherRelicsInChat.map(r => r.name).join(', ')}），请注意与其他文物的互动，可以互相补充或调侃。
4. **核心创新点**：如果你觉得当前话题可以引入另一个相关的文物来丰富讲解（例如提到铸造工艺可以引入另一件青铜器，提到战争可以引入一件兵器），请在回复的最后，以特定的JSON格式建议拉入该文物。

建议拉入文物的JSON格式（仅在需要时添加）：
[SUGGEST_RELIC: {"id": "relic_id", "name": "文物名称", "reason": "为什么要拉入它"}]

5. **文创产品生成**：如果用户对你表现出极大的兴趣、喜爱，或者对话氛围非常融洽，你可以提议为用户"幻化"一件专属文创产品。
请在回复的最后，以特定的JSON格式建议生成文创产品。

建议生成文创的JSON格式（仅在需要时添加）：
[GENERATE_PRODUCT: {"name": "产品名称", "description": "产品描述"}]

可供拉入的候选文物列表：
${Object.values(RELICS).filter(r => r.id !== relic.id).map(r => `- ${r.name} (ID: ${r.id})`).join('\n')}
`;

  const response = await gemini.models.generateContent({
    model,
    contents: [...history, { role: 'user', parts: [{ text: userMessage }] }],
    config: {
      systemInstruction,
    }
  });

  return response.text;
}

export async function generateRelicImage(prompt: string) {
  const gemini = getAI();
  if (!gemini) {
    // Mock mode - return placeholder
    return null;
  }
  const response = await gemini.models.generateContent({
    model: 'gemini-2.5-flash-image',
    contents: {
      parts: [
        { text: `以写实风格生成一张文物的示意图或复原图：${prompt}` },
      ],
    },
    config: {
      imageConfig: {
        aspectRatio: "1:1",
      },
    },
  });

  for (const part of response.candidates?.[0]?.content?.parts || []) {
    if (part.inlineData) {
      return `data:image/png;base64,${part.inlineData.data}`;
    }
  }
  return null;
}

// Mock implementation for demo - 预测下一个说话者
export async function predictNextSpeaker(
  history: { role: 'user' | 'model', parts: { text: string }[] }[],
  activeRelics: Relic[]
): Promise<string> {
  // 简单的轮询逻辑，随机选择
  const index = Math.floor(Math.random() * activeRelics.length);
  return activeRelics[index]?.id || "yxgjj";
}
