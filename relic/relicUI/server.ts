import express from "express";
import { createServer as createViteServer } from "vite";
import path from "path";
import { fileURLToPath } from "url";
import { WebSocketServer, WebSocket } from "ws";
import { createServer } from "http";
import { 
  RELICS, 
  identifyRelic, 
  generateRelicResponse, 
  predictNextSpeaker, 
  generateRelicImage,
  Relic
} from "./src/services/geminiService.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

interface Session {
  id: string;
  type: 'single' | 'group';
  title: string;
  relicIds: string[];
  topic?: string;
  messages: any[];
  updatedAt: string;
}

const sessions: Record<string, Session> = {};

async function startServer() {
  const app = express();
  const server = createServer(app);
  const wss = new WebSocketServer({ server });
  const PORT = 5851;

  app.use(express.json({ limit: '50mb' }));

  // API routes
  app.get("/api/health", (req, res) => {
    res.json({ status: "ok" });
  });

  app.post("/api/v1/sessions/identify", async (req, res) => {
    const { image } = req.body;
    try {
      const name = await identifyRelic(image);
      const matchedRelic = Object.values(RELICS).find(r => name.includes(r.name)) || RELICS["yxgjj"];
      
      const sessionId = `s_${Date.now()}`;
      const session: Session = {
        id: sessionId,
        type: 'single',
        title: `与${matchedRelic.name}的对话`,
        relicIds: [matchedRelic.id],
        messages: [],
        updatedAt: new Date().toISOString()
      };
      sessions[sessionId] = session;

      res.json({
        session_id: sessionId,
        relic_info: matchedRelic,
        first_message: `尔等何人，竟敢惊动本王宝剑？`
      });
    } catch (error) {
      res.status(500).json({ error: error.message });
    }
  });

  app.post("/api/v1/sessions/group", (req, res) => {
    const { relic_ids, topic } = req.body;
    const sessionId = `s_group_${Date.now()}`;
    const session: Session = {
      id: sessionId,
      type: 'group',
      title: topic || "文物群聊",
      relicIds: relic_ids,
      topic,
      messages: [],
      updatedAt: new Date().toISOString()
    };
    sessions[sessionId] = session;
    res.json({ session_id: sessionId, topic, members: relic_ids.map(id => RELICS[id]) });
  });

  app.post("/api/v1/relics/:id/like", (req, res) => {
    const relic = RELICS[req.params.id];
    if (relic) {
      relic.likes = (relic.likes || 0) + 1;
      res.json({ success: true, likes: relic.likes });
    } else {
      res.status(404).json({ error: "Relic not found" });
    }
  });

  app.get("/api/v1/sessions", (req, res) => {
    const list = Object.values(sessions).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
    res.json(list.map(s => ({
      session_id: s.id,
      type: s.type,
      title: s.title,
      last_message: s.messages[s.messages.length - 1]?.text || "",
      updated_at: s.updatedAt,
      relics: s.relicIds.map(id => RELICS[id])
    })));
  });

  app.get("/api/v1/sessions/:id/messages", (req, res) => {
    const session = sessions[req.params.id];
    if (!session) return res.status(404).json({ error: "Session not found" });
    res.json(session.messages);
  });

  app.delete("/api/v1/sessions/:id", (req, res) => {
    delete sessions[req.params.id];
    res.json({ status: "ok" });
  });

  // WebSocket logic
  wss.on("connection", (ws) => {
    ws.on("message", async (data) => {
      const payload = JSON.parse(data.toString());
      const { type, session_id, content, sender_id } = payload;

      if (type === "message") {
        const session = sessions[session_id];
        if (!session) return;

        // Save user message
        const userMsg = {
          id: Date.now().toString(),
          role: 'user',
          sender: '我',
          text: content,
          timestamp: new Date()
        };
        session.messages.push(userMsg);
        session.updatedAt = new Date().toISOString();

        // Multi-agent orchestration
        const history = session.messages.map(m => ({
          role: m.role,
          parts: [{ text: m.text }]
        }));

        const activeRelics = session.relicIds.map(id => RELICS[id]);
        
        // 1. Predict who speaks next
        const nextSpeakerId = await predictNextSpeaker(history, activeRelics);
        const relic = RELICS[nextSpeakerId];

        // 2. Generate response
        const responseText = await generateRelicResponse(
          relic,
          history,
          content,
          activeRelics.filter(r => r.id !== relic.id),
          session.type === 'group'
        );

        if (responseText) {
          // Handle tool calls (Image Gen)
          const imageMatch = responseText.match(/\[GENERATE_IMAGE: "(.*?)"\]/);
          let cleanText = responseText.replace(/\[GENERATE_IMAGE: ".*?"\]/g, '').trim();
          
          // Handle suggestions
          const suggestionMatch = cleanText.match(/\[SUGGEST_RELIC: (.*?)\]/);
          cleanText = cleanText.replace(/\[SUGGEST_RELIC: .*?\]/g, '').trim();

          // Handle Cultural Creative Products
          const creativeMatch = cleanText.match(/\[GENERATE_CREATIVE: "(.*?)"\]/);
          cleanText = cleanText.replace(/\[GENERATE_CREATIVE: ".*?"\]/g, '').trim();

          const modelMsg = {
            id: (Date.now() + 1).toString(),
            role: 'model',
            sender: relic.name,
            text: cleanText,
            timestamp: new Date(),
            relicId: relic.id
          };
          session.messages.push(modelMsg);

          // Send back to client
          ws.send(JSON.stringify({
            type: "message",
            session_id,
            data: {
              sender_id: relic.id,
              sender_name: relic.name,
              content: cleanText,
              is_final: true,
              extra: {
                suggestion: suggestionMatch ? JSON.parse(suggestionMatch[1]) : null,
                creative: creativeMatch ? creativeMatch[1] : null
              }
            }
          }));

          // If image gen requested
          if (imageMatch) {
            ws.send(JSON.stringify({ type: "status", content: "正在为您绘制复原图..." }));
            const imageUrl = await generateRelicImage(imageMatch[1]);
            if (imageUrl) {
              ws.send(JSON.stringify({
                type: "tool_result",
                session_id,
                data: {
                  tool_id: "t_image_gen",
                  image_url: imageUrl,
                  caption: `根据描述生成的复原图：${imageMatch[1]}`
                }
              }));
            }
          }
        }
      }
    });
  });

  // Vite middleware for development
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    app.use(express.static(path.join(__dirname, "dist")));
    app.get("*", (req, res) => {
      res.sendFile(path.join(__dirname, "dist", "index.html"));
    });
  }

  server.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on http://localhost:${PORT}`);
  });
}

startServer();
