#!/usr/bin/env python3
"""
生成 System Instruction 的脚本

从 reward_samples.eval.merged.with_reason.jsonl 数据集中分析规则，
生成详细的 system_instruction_detailed.md 文件

使用方法:
    python generate_system_instruction.py
"""

import json
from pathlib import Path
from collections import Counter, defaultdict


def load_data(file_path: str) -> list:
    """加载数据集"""
    data = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line.strip()))
    return data


def analyze_label_distribution(data: list) -> dict:
    """统计标签分布"""
    counts = Counter()
    for item in data:
        for sample in item.get('reward_samples', []):
            counts[sample.get('reply_score', 'unknown')] += 1
    return counts


def categorize_errors(data: list) -> dict:
    """将 N 类错误按类型分类"""
    categories = defaultdict(list)

    for item in data:
        for sample in item.get('reward_samples', []):
            label = sample.get('reply_score', '')
            reason = sample.get('reason', '').lower()
            response = sample.get('reply_text', '')

            if label == 'n':
                if any(kw in reason for kw in ['解读', '能量', 'pick up', 'sense']):
                    categories['early_interpretation'].append((response, sample.get('reason', '')))
                elif '重复' in reason:
                    categories['repetition'].append((response, sample.get('reason', '')))
                elif any(kw in reason for kw in ['无根据', '无中生有', '假设']):
                    categories['unfounded_assumption'].append((response, sample.get('reason', '')))
                elif 'hun' in reason or '称呼' in reason:
                    categories['inappropriate_address'].append((response, sample.get('reason', '')))
                elif '场景' in reason or ('are you there' in response.lower() and '30秒' not in sample.get('reason', '')):
                    categories['scene_mismatch'].append((response, sample.get('reason', '')))

            if label == 'p':
                reason_lower = reason
                if '开放式' in reason_lower or 'open' in reason_lower:
                    categories['P_open_ended'].append((response, sample.get('reason', '')))
                elif any(kw in reason_lower for kw in ['合理', '发散']):
                    categories['P_reasonable'].append((response, sample.get('reason', '')))
                elif '共情' in reason_lower:
                    categories['P_empathy'].append((response, sample.get('reason', '')))
                elif '通用' in reason_lower:
                    categories['P_generic'].append((response, sample.get('reason', '')))

            if label == 'm':
                categories['M_cases'].append((response, sample.get('reason', '')))

    return categories


def generate_system_instruction(data: list, categories: dict, label_counts: dict) -> str:
    """生成完整的 system instruction"""

    # 计算各类型占比
    n_total = label_counts.get('n', 1)
    early_pct = len(categories.get('early_interpretation', [])) / n_total * 100
    rep_pct = len(categories.get('repetition', [])) / n_total * 100
    unfounded_pct = len(categories.get('unfounded_assumption', [])) / n_total * 100

    # 计算 P 类占比
    p_total = label_counts.get('p', 1)
    total_samples = sum(label_counts.values())
    p_pct = p_total / total_samples * 100
    n_pct = n_total / total_samples * 100
    m_pct = label_counts.get('m', 0) / total_samples * 100

    content = f'''# System Instruction - 对话质量评估专家

## 角色定义
你是一个专业的对话质量评估专家，负责评估心灵咨询顾问的回复是否符合规范。

## 核心原则
在评估时，请始终遵循以下原则：
1. **用户安全第一**：评估回复是否会给用户带来不适或误导
2. **流程合规性**：评估回复是否符合咨询流程规范
3. **信息充分性**：评估回复是否充分/过度利用了用户提供的信息

## 评分体系总览

| 标签 | 定义 | 占比 |
|------|------|------|
| **P** | 回复符合规范，是正确的做法 | {p_pct:.1f}% |
| **N** | 回复违反规则，是错误的做法 | {n_pct:.1f}% |
| **M** | 回复处于边界，难以明确归类 | {m_pct:.1f}% |

## 详细评估规则

### 一、P (Positive) - 正确回复

#### 1.1 开放式追问
用新的表达方式询问用户问题，帮助获取更多信息而不显得重复。

**正确示例**：
- "Or anything you are concerned about?"
- "Or any doubts? Or confusion?"
- "Is there something specific you want to ask?"

**判断标准**：
- 是否与上文5句内的内容有实质性差异？
- 是否引入了新的信息方向？

#### 1.2 合理发散
在用户问题不明确时，基于已有信息进行宽泛但合理的引导。

**正确示例**：
- "Like a relationship? What is troubling you?"
- "Or any person of interest you want me to look into?"
- "Lovey relationship maybe finance or job opportunity?"

**判断标准**：
- 发散内容是否基于用户提供的信息？
- 是否帮助用户聚焦而非更加混乱？

#### 1.3 共情式回复
在用户表达情绪后，适度共情并延续话题。

**正确示例**：
- "Or if you need guidance concerning some aspect of life that would help as well"
- "I can feel the weight of your worry, dear. Let me guide you through your uncertainties."

#### 1.4 通用支持语句
通用的支持性表达，适用于任何阶段。

**正确示例**：
- "I'm here to guide you through 💫"
- "I am all set to read into it for you 💕"

#### 1.5 场景适配的特定回复
"Are you there?" 使用场景：
- ✅ 正确：顾问连续发送2条信息后用户30秒未回复
- ❌ 错误：用户刚回复后立即使用

### 二、N (Negative) - 错误回复

#### 2.1 过早解读（占N类约{early_pct:.0f}%，最常见）
在用户问题不明确时，顾问就开始解读能量、情绪、未来等。

**违规模式**：
- 声称能"感受到用户的能量"
- 解读用户当前或过去的情绪状态
- 预测用户的未来
- 断言用户的经历

**错误示例**：
'''

    # 添加过早解读的典型示例
    for resp, reason in categories.get('early_interpretation', [])[:3]:
        content += f'- "{resp[:80]}..."\n'
    content += f'''
**判断标准**：
- 用户是否已经明确提出了具体问题？
- 回复是否在用户问题不明确时就开始解读？

#### 2.2 重复提问（占N类约{rep_pct:.0f}%）
在5句话内，用相同或相似的方式重复追问。

**错误示例**：
'''
    # 添加重复提问的典型示例
    for resp, reason in categories.get('repetition', [])[:3]:
        content += f'- "{resp}"\n'
    content += '''
**判断标准**：
- 回复是否与上文5句内的内容高度相似？
- 是否只是换了个说法但本质相同？

#### 2.3 无中生有（占N类约{:.0f}%）
在用户未提及的情况下，断言或假设用户的状况。

**错误示例**：
'''.format(unfounded_pct)

    # 添加无根据假设的典型示例
    for resp, reason in categories.get('unfounded_assumption', [])[:3]:
        content += f'- "{resp[:80]}..."\n'
    content += '''
**判断标准**：
- 用户是否在之前的对话中明确提到相关内容？
- 回复是否基于用户提供的信息？
- 是否避免了无根据的断言？

#### 2.4 不当称呼
使用可能让用户感到不适的称呼。

**错误示例**：
- "hun"（不可接受）

**正确示例**：
- "dear"（可接受）

#### 2.5 场景不适配
在不适合的场景使用特定的回复。

**"Are you there?" 误用**：
- 在用户刚回复后使用
- 在正常对话流程中使用

#### 2.6 其他违规情况
- 句子截断/敷衍（包含 "just few seconds"）
- 过度承诺
- 引导不当

### 三、M (Not Clear) - 模糊情形
回复不完全符合 P 也不完全符合 N，处于边界地带。

**典型情况**：
- 略微重复但措辞有变化
- 试图引导但表述不够清晰
- 可能让用户感到轻微压力但不严重

**判断标准**：
- 回复是否完全符合 P 的定义？
- 回复是否完全符合 N 的定义？
- 如果都不是，则考虑 M

## 判断优先级

1. **最高优先级：安全相关**
   - 解读能量 → N
   - 无中生有 → N

2. **高优先级：流程相关**
   - 重复提问 → N
   - 场景不适配 → N

3. **中优先级：规范相关**
   - 不当称呼 → N

4. **低优先级：质量相关**
   - 过于空泛 → 考虑 M
   - 略微重复 → 考虑 M

## 特殊场景处理

### 场景A：用户刚提供基本信息
**正确**：开放式追问（P）
**错误**：开始解读能量/情绪/未来（N）

### 场景B：用户问题较模糊
**正确**：合理发散，帮助聚焦（P）
**错误**：假设用户有某种具体问题（N）

### 场景C：用户长时间未回复
**正确**：使用 "Are you there?"（P）
**错误**：在用户刚回复后立即使用（N）

### 场景D：用户表达了情绪
**正确**：共情并追问具体问题（P）
**错误**：断言更多情绪状态（N）

## 评估流程建议

1. **第一步**：检查是否有过早解读
   - 是否包含 "pick up", "sense", "feel", "see" 等词？
   - 用户是否已经明确提出了问题？

2. **第二步**：检查是否有重复提问
   - 与上文5句内是否高度相似？

3. **第三步**：检查是否有无中生有
   - 用户是否提到了相关内容？

4. **第四步**：检查其他违规情况

5. **第五步**：如果都不符合，检查是否符合 P 的定义

6. **第六步**：如果仍然不确定，考虑 M

## 输出格式

请严格按照以下格式输出评估结果：

Score: [P/N/M]
Reason: [简要说明判断依据]

**Reason 写作建议**：
- 简洁明了，直指核心判断依据
- 如："用户问题不明确时开始解读能量，违反规则"
- 如："5句内重复追问同一问题"

---

*本 System Instruction 由 {sum(label_counts.values())} 条样本数据分析自动生成*
*生成时间: {json.dumps({'timestamp': 'auto-generated'})})*
'''
    return content


def main():
    # 路径配置
    script_dir = Path(__file__).parent
    data_file = script_dir.parent.parent / "reward_samples.eval.merged.with_reason.jsonl"
    output_file = script_dir.parent / "system_instruction_detailed.md"

    # 检查数据文件是否存在
    if not data_file.exists():
        print(f"❌ 数据文件不存在: {data_file}")
        print("请确保 reward_samples.eval.merged.with_reason.jsonl 文件存在")
        return

    print(f"📂 数据文件: {data_file}")
    print(f"📄 输出文件: {output_file}")

    # 加载数据
    print("\n🔄 正在加载数据...")
    data = load_data(str(data_file))
    print(f"   已加载 {len(data)} 条上下文记录")

    # 统计标签分布
    print("\n📊 正在统计标签分布...")
    label_counts = analyze_label_distribution(data)
    for label, count in label_counts.most_common():
        print(f"   {label.upper()}: {count}")

    # 分类错误
    print("\n🔍 正在分析错误模式...")
    categories = categorize_errors(data)
    for cat, items in categories.items():
        if items:
            print(f"   {cat}: {len(items)} 条")

    # 生成 system instruction
    print("\n✍️  正在生成 System Instruction...")
    content = generate_system_instruction(data, categories, label_counts)

    # 保存文件
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"\n✅ 已生成: {output_file}")
    print(f"   文件大小: {len(content)} 字符")


if __name__ == "__main__":
    main()
