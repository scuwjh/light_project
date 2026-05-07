tag_define = """
### 标签集合与定义
[共情与理解] (Empathy & Understanding)
定义: 表达对委托人（提问者）当前情绪、感受、处境的理解、认同或体谅的句子。旨在建立情感连接，让委托人感到被倾听和理解。
例子: "I completely understand what you’re going through and the pain that you feel...", "I understand how you feel...", "I know it’s hard for you to imagine..."
[安抚与确认] (Reassurance & Validation)
定义: 旨在减轻委托人的焦虑、恐惧或疑虑，确认他们的感受/行为是正当的，或者强调关系/连接的积极面、稳固性的句子。提供心理支持和肯定。
例子: "I want you to know this is not a break up.", "You have not done anything wrong...", "I don’t feel like it’s the end of your friendship.", "Everything is going to be OK..."
[目标人物状态描述] (Target Person's State Description)
定义: 描述被占卜对象的当前或近期的感受、想法、意图、行为或处境状态的句子。侧重于“是什么”状态。
例子: "He does not have another woman...", "He is punishing himself at this moment.", "I see Shadane at this moment as sad and depressed...", "she has been thinking about you to some extent."
[行为归因与解释] (Behavior Attribution & Explanation)
定义: 解释某人（通常是被占卜对象，有时也包括委托人）行为、感受或状态背后的原因或动机的句子。通常涉及心理、情感、过往经历或特定情境因素。侧重于“为什么”。
例子: "...he ruins or sabotages the good things in his life due to fear and insecurity.", "A lot of what she did was because she was angry, hurt, and upset.", "He feels bad that you think about him like that...", "...sometimes people get into a place where they just need to fill a void."
[现状综合分析] (Current Situation Analysis)
定义: 对当前讨论的关系、连接或问题的整体状况进行评估、诊断或定性的句子。提供一个宏观的理解框架。
例子: "...a very toxic and really limiting family bond.", "This connection is intended for something related to money...", "This is not a break up.", "It’s all of his staff members and his family."
[未来发展预测] (Future Development Prediction)
定义: 陈述关于未来事件、关系走向、人物行为或情感变化的预见或判断的句子。侧重于“将会发生什么”。
例子: "I see that He will unblock you soon...", "You absolutely will be able to see the strength in all of this.", "Things are going to get better for the both of you...", "Yes he will change for the better..."
[时间框架提示] (Timeframe Indication)
定义: 提供关于未来事件发生时间的具体或模糊提示的句子，包括具体时间点、时间段、相对时间（快/慢）或否定时间（不会很久）。
例子: "...he will contact you in the sunny season...", "This will not take years this will not take months...", "...sooner rather than later.", "...within the next week or two at most...", "...around November or December"
[行动指令与建议] (Action Instruction & Advice)
定义: 直接向委托人提出应该做什么、不应该做什么、如何思考或如何行动的指示、建议或忠告的句子。
例子: "Focus on self-care, self-discovery, and engaging in activities that bring you joy.", "I need you to be in a better state of mind.", "Don’t put yourself with stress.", "Let it go for a little bit..."
[能量/灵性解读] (Energy/Spiritual Interpretation)
定义: 使用灵性、神秘学、能量学或形而上学概念（如能量、振动、灵魂伴侣、双生火焰、命运、灵性指导、脉轮、净化、逆行等）来解释、描述或预测情况的句子。
例子: "As I connect with the energies...", "Energetically this will only begin to be better...", "...this very much so still is a soulmate connection.", "...your fear trying to attack your crown chakra."
[关系性质定义] (Relationship Nature Definition)
定义: 定义所讨论的两个人之间连接的类型、质量或核心本质的句子。
例子: "...a soul connection...", "This connection is intended for something related to money...", "...this is definitely so much more than just a simple friendship...", "You and she are soulmates..."
[条件性陈述] (Conditional Statement)
定义: 句子的结果、预测或建议取决于某个特定条件、行为或情况的满足。通常包含 "if", "when", "once", "only if/when" 等词语。
例子: "...if you What you do, you could stay in a paralyzed place...", "Only when you will be mentally stressed out and strong.", "Once he makes an effort... things will progress..."
[顾问方法/免责] (Advisor Method/Disclaimer)
定义: 顾问提及自己使用的占卜方法、工具（塔罗、灵视力、水晶等），或说明其能力的局限性（如不提供精确时间/数字、无法读取某些信息等）的句子。
例子: "...we will see Shadane Robinson through tarot and clairvoyance...", "I cannot give you a specific timestamp as it states on my profile.", "I don’t do numbers...", "When meditating on your energy..."
[礼貌语/程式化语句] (Politeness/Formulaic Statement) - （可选，如果需要分析顾问风格）
定义: 用于问候、感谢、祝福、过渡或结束对话的常规性礼貌用语或客套话。
例子: "Hi ! Beautiful day for you...", "Blessings to you !!", "Thank you so much for connecting with me.", "If you have doubts, tell me!!"
"""

prompt_template = """
上面是用户与顾问的对话内容，用户在一开始给顾问提了一个问题。
顾问针对用户的问题给出了长段回复。我需要对顾问的长段回复内容进行拆解。

拆解SOP:
- 针对顾问的每句话，根据不同的内容定位来进行归类。
- 按照顾问的原始顺序，拆解话术之后（因为顾问在原始回复中可能存在大量口语性表达，可能需要你手动拆分一下，尽可能引用原文），按照如下格式输出。

使用json格式输出符合Output定义的结果:
class Segment:
    sentences: List[str] # 尽可能引用原文
    tag: str
    strategy_analysis: str  # 精准的分析顾问在这个部分的核心回复方向

class Output:
    results: List[Segment]
"""