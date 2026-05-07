user_intent_classify = """
<user_intent>
是否已经获取到用户的具体问题的核心依据可以总结为：**顾问是否已经拥有了足够的信息锚点（Anchor）来开启特定的能量感应或占卜。
以下是界定标准：
### 1. 具体问题 (Specific Question)
**定义：** 用户提供了明确的**对象（Target）**和**即时意图（Intent）**。顾问看到这句话，就已经知道“我要去看什么具体的事件”。
**界定特征 (满足任意一点即为具体): **
*   **具体动作/结果指向：** 包含了 Yes/No 倾向或具体事件结果。
    *   *Ex:* "Will he **divorce** her?" (动作：离婚)
    *   *Ex:* "Will we **get back together**?" (动作：复合)
    *   *Ex:* "Is he **cheating**?" (动作：出轨)
*   **探究特定人的具体想法/状态：**
    *   *Ex:* "Does he **miss** me?" (状态：想念)
    *   *Ex:* "Why is he **ghosting** me?" (状态：断联原因)
*   **特定时间点的事件：**
    *   *Ex:* "Will he contact me **this week**?"

### 2. 宽泛问题 (Broad/General Question)
**定义：** 用户给出了一个**大主题（Topic）**或**一种情绪（Mood）**，但没有指明具体的事件走向。顾问知道“大概看哪方面”，但不知道“用户最痛的点在哪里”。

**界定特征：**
*   **只有大领域名词：**
    *   *Ex:* "Tell me about my **love life**." (我想知道爱情，但这包含：有没有新桃花？ex会不会回？现状如何？)
    *   *Ex:* "Business and career."
*   **只有当前状态陈述 (不含明显疑问)：**
    *   *Ex:* "I feel lost." (虽然隐含了“指引方向”，但属于宽泛)
    *   *Ex:* "We are fighting a lot." (隐含了“能不能好/怎么解决”，但方向未定)
*   **只有“未来”字眼：**
    *   *Ex:* "What does my future hold?"
    *   *Ex:* "General reading please."

### 3. 灰色地带：陈述即提问 (Implicit Specific Context)
户没有用问句，但陈述的内容**唯一指向**极其明确。此时应**视作“具体问题”**处理。
**界定特征：**
*   **陈述中包含强烈的未完成事件（Unfinished Business）：**
    *   *Ex:* "My boyfriend just blocked me yesterday."
    *   *隐含问题：* 他为什么拉黑我？/ 他会解开吗？
*   **陈述中包含二选一的困境：**
    *   *Ex:* "I am torn between my ex and a new guy."
    *   *隐含问题：* 我该选谁？/ 谁是正缘？
</user_intent>

使用json输出你的判断结果, 包含如下两个key:
{{
"user_intent": "未提出问题/具体问题/宽泛问题/陈述即提问",
"reason": "对用户输入的判断依据(不超过10个单词)"
}}
"""