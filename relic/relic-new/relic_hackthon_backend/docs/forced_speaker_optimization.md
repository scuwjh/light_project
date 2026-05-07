# 强制发言者和 Fallback 响应优化

## 问题分析

### 原始问题
用户发送"可以把后母戊鼎也拉进群吗？"时，四羊方尊被强制发言，但：
1. 四羊方尊的 LLM 调用超时（2分钟）
2. 回退到简单的 fallback 响应
3. 强制发言者标记没有被清除，导致下次用户消息时仍然强制四羊方尊发言

### 根本原因
1. **强制发言者清除逻辑不完善**：只有在决策匹配时才清除，但用户发新消息时应该总是清除
2. **LLM 超时时间过短**：120 秒对于复杂对话可能不够
3. **Fallback 响应过于简单**：只是简单重复用户问题，没有真正理解意图

## 修复方案

### 1. 强制发言者清除逻辑优化

**修改文件**: `src/relic_backend/services/chat_service.py`

**修改内容**:
```python
# 用户发送新消息，重置连续发言计数器和强制发言者
self._continuous_turns[session_id] = 0
self._forced_speakers.pop(session_id, None)
logger.info("handle_chat reset continuous turns and forced speaker: session_id=%s", session_id)
```

**效果**: 用户每次发送新消息时，都会清除强制发言者标记，避免旧的 @ 影响新的对话。

### 2. 增加 LLM 超时时间

**修改文件**: `src/relic_backend/config.py`

**修改内容**:
```python
charaboard_timeout_seconds=_read_float("CHARABOARD_TIMEOUT_SECONDS", 180.0)
```

**效果**:
- 默认超时从 120 秒增加到 180 秒（3分钟）
- 减少因超时导致的 fallback 响应
- 可通过环境变量 `CHARABOARD_TIMEOUT_SECONDS` 自定义

### 3. 改进 Fallback 响应逻辑

**修改文件**: `src/relic_backend/agents/relic_agent.py`

**新增关键词匹配**:
- **邀请场景**: "邀请"、"拉进群"、"加入" → "好主意！让我们邀请更多文物朋友一起聊聊，这样话题会更有趣。"
- **疑问句**: "可以...吗/么" → "当然可以！{文物名}很乐意继续这个话题。"
- **感谢**: "谢谢"、"感谢"、"多谢" → "不客气！{文物名}很高兴能与你分享这些。"
- **继续**: "继续"、"接着"、"然后呢" → "好的，让我继续讲述{文物名}的故事..."
- **问候**: "您好" → "我是{文物名}，很高兴与你对话。"
- **介绍**: "介绍" → "我乃{文物名}，性格{性格}。"

**效果**: 即使 LLM 超时，fallback 响应也能更好地理解用户意图，提供更自然的回复。

## 测试验证

### 场景 1: 用户 @ 文物后发新消息
**之前**: 强制发言者标记保留，新消息仍然强制该文物发言
**之后**: 强制发言者标记被清除，LLM 正常判断谁应该发言

### 场景 2: LLM 超时
**之前**: 120 秒超时，返回简单的"我愿继续讲述"
**之后**:
- 180 秒超时，减少超时概率
- 如果超时，fallback 响应更智能，能识别邀请、疑问等意图

### 场景 3: 邀请文物进群
**之前**: Fallback 响应 "四羊方尊在此，关于「可以把后母戊鼎也拉进群吗？」我愿继续讲述。"
**之后**: Fallback 响应 "好主意！让我们邀请更多文物朋友一起聊聊，这样话题会更有趣。"

## 配置说明

### 环境变量
```bash
# LLM 请求超时时间（秒）
CHARABOARD_TIMEOUT_SECONDS=180
```

### 日志监控
```bash
# 查看强制发言者清除日志
tail -f logs/app.log | grep "forced speaker"

# 查看 LLM 超时日志
tail -f logs/app.log | grep "ReadTimeout"
```

## 相关文件

- `src/relic_backend/services/chat_service.py` - 强制发言者清除逻辑
- `src/relic_backend/config.py` - 超时配置
- `src/relic_backend/agents/relic_agent.py` - Fallback 响应逻辑
- `README.md` - 配置文档更新

## 后续优化建议

1. **动态超时**: 根据消息长度和历史记录动态调整超时时间
2. **Fallback 优先级**: 当 LLM 超时时，可以尝试使用更简单的模型作为 fallback
3. **强制发言者过期**: 设置强制发言者的过期时间（如 5 分钟），避免长时间保留
4. **监控告警**: 当 LLM 超时率超过阈值时发送告警
