#!/usr/bin/env python3
"""分析 continuous_turns 的统计逻辑问题"""

print("=== continuous_turns 统计逻辑分析 ===\n")

print("问题：continuous_turns 只在以下情况重置为 0：")
print("  1. decision.mode == 'none' 时（在 handle_chat 中，第 159 行）")
print("  2. decision.mode == 'none' 时（在 _auto_continue_conversation 中，第 344 行）")
print()

print("但是，当用户发送新消息时，continuous_turns 并没有被重置！")
print()

print("=== 模拟场景 ===\n")

# 模拟 session 的消息流程
continuous_turns = {}
session_id = "g_4c5188245cbb"

print("初始状态: continuous_turns = {}")
print()

print("1. User: 'hello'")
print("   -> 余省回复 (turns += 1)")
continuous_turns[session_id] = continuous_turns.get(session_id, 0) + 1
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]}")

print("   -> auto_continue: 沈铨回复 (turns += 1)")
continuous_turns[session_id] = continuous_turns.get(session_id, 0) + 1
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]}")

print("   -> auto_continue: 清乾隆回复 (turns += 1)")
continuous_turns[session_id] = continuous_turns.get(session_id, 0) + 1
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]}")

print("   -> auto_continue: 检查 turns >= 3，停止")
print()

print("2. User: '你们互相先聊一聊'")
print(f"   ⚠️  用户发新消息，但 continuous_turns 没有重置！")
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]} (仍然是 3)")
print("   -> 余省回复 (turns += 1)")
continuous_turns[session_id] = continuous_turns.get(session_id, 0) + 1
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]}")

print("   -> auto_continue: 检查 turns >= 3，停止 ❌")
print("   ⚠️  虽然决策是让余省继续说话，但因为 turns=4 >= 3，直接 return，不会继续")
print()

print("3. User: '@沈铨松石火鸡图 你怎么说'")
print(f"   ⚠️  用户发新消息，但 continuous_turns 仍然没有重置！")
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]} (仍然是 4)")
print("   -> 沈铨回复 (turns += 1)")
continuous_turns[session_id] = continuous_turns.get(session_id, 0) + 1
print(f"   continuous_turns[{session_id}] = {continuous_turns[session_id]}")

print("   -> auto_continue: 检查 turns >= 3，停止 ❌")
print("   ⚠️  虽然决策是让余省继续说话，但因为 turns=5 >= 3，直接 return，不会继续")
print()

print("=== 根本原因 ===\n")
print("continuous_turns 的设计意图是：")
print("  - 防止文物连续自动回复太多次（避免刷屏）")
print("  - 当用户发送新消息时，应该重置计数器，开始新的对话轮次")
print()
print("但是代码中缺少了关键逻辑：")
print("  ❌ 在 handle_chat 开始时，如果 is_user_message=True，应该重置 continuous_turns")
print()

print("=== 修复方案 ===\n")
print("在 chat_service.py 的 handle_chat 方法中，添加：")
print()
print("```python")
print("# 只有用户消息才保存到数据库")
print("if is_user_message:")
print("    self._session_repo.append_message(...)")
print("    # 用户发送新消息，重置连续发言计数器")
print("    self._continuous_turns[session_id] = 0")
print("```")
print()

print("=== 验证修复后的行为 ===\n")
continuous_turns = {}
print("1. User: 'hello'")
continuous_turns[session_id] = 0  # 重置
print(f"   重置: continuous_turns[{session_id}] = 0")
print("   -> 余省回复 (turns = 1)")
print("   -> 沈铨回复 (turns = 2)")
print("   -> 清乾隆回复 (turns = 3)")
print("   -> 停止")
print()

print("2. User: '你们互相先聊一聊'")
continuous_turns[session_id] = 0  # 重置
print(f"   重置: continuous_turns[{session_id}] = 0")
print("   -> 余省回复 (turns = 1)")
print("   -> auto_continue: 继续 ✅")
print("   -> 沈铨回复 (turns = 2)")
print("   -> auto_continue: 继续 ✅")
print("   -> 清乾隆回复 (turns = 3)")
print("   -> auto_continue: 停止")
print()

print("3. User: '@沈铨松石火鸡图 你怎么说'")
continuous_turns[session_id] = 0  # 重置
print(f"   重置: continuous_turns[{session_id}] = 0")
print("   -> 沈铨回复 (turns = 1)")
print("   -> auto_continue: 继续 ✅")
print("   -> 余省回复 (turns = 2)")
print("   -> auto_continue: 继续 ✅")
print()
