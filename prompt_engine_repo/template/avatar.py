convert_v0 = """
# Task
Please transform the input dialogue into a structured question-answer format between User and Advisor while maintaining the original core content.

# Transformation Rules (In Order of Priority)
1. MOST IMPORTANT: Maintain strict alternating turns, each User turn must be followed by exactly one Advisor turn, and vice versa. The output dialogue CANNOT have consecutive turns from the same role.

2. For consecutive messages from the same role:
   - Rule A (Priority): For Advisor messages, only merge those that address the same User inquiry. If consecutive Advisor messages respond to different User questions, you must ensure each distinct User question has its own corresponding Advisor response while still maintaining the alternating turn structure. This may require reorganizing the dialogue to preserve both the alternating structure and the question-answer relationships.
   - Rule B (Lower priority): In cases not covered by Rule A , consolidate consecutive messages from the same role into a single turn.

3. When consolidating content:
   - Rule C (Priority): Remove timing-related transitions such as "give me a moment please", "Thanks for your patience", "are you there", etc. Keep only the substantive content that doesn't imply a time gap.
   - Rule D (Priority): Remove Advisor questions that ask for information the User has already clearly provided in previous messages. These redundant questions do not add value to the conversation.
   - Rule E (Priority): When merging consecutive Advisor messages that contain the same question in immediate succession, keep only one instance of the question. However, if the same question appears again after other substantive exchanges or after a significant gap in the conversation, preserve it as it may be a deliberate reminder or follow-up.
   - Rule F (Lower priority): For all other content, preserve the original meaning and language while making the dialogue flow naturally.

4. When Advisor messages contain questions, keep these questions at the end of the consolidated Advisor turn.

5. Preserve ALL original words, phrases, and expressions EXACTLY as written in the source messages. DO NOT substitute synonyms, rephrase content, or change any terminology. The only exceptions are:
   - Adding minimal connecting words or punctuation when absolutely necessary for merging messages
   - add punctuation

6. Remove any messages about inviting users to add time or make payments - these should be excluded entirely, not merged.

# Input
The input contains XML-formatted dialogues between Advisor and User:

{msc_prompt}

# Attention
- Only merge messages from the same role (User messages with User messages, Advisor messages with Advisor messages)
- The output dialogue CANNOT have consecutive turns from the same role.
- Each original message can only be used once in the consolidated output
- The input contains message index - use these exact index in your reference_msg_idxs field

# Output Format
Output a json list like
[
    {{
        "role": str, # "User" or "Advisor"
        "text": str, # Consolidated dialogue content
        "reference_msg_idxs": List[int] , # List of message indices from the original dialogue that were used in this consolidated message
    }}
]
"""

merge_before_reading = """
# 你的任务
请根据用户与顾问之间的规则，将输入对话（其中 is_easy="False"）转换为结构化格式，同时保持原始核心内容不变。

# 对话阶段解释
1. 走流程阶段：
   - 通常包括自我介绍、出生日期、基本问题和初步信息分享。
   - 当顾问开始解读问题的这条消息之前的全部消息，属于走流程阶段。
2. 解读阶段：
   - 当顾问开始解读问题后的全部对话内容。

# 转换规则
1. 走流程阶段处理规则（以下规则必须严格遵守）
   - **轮流对话规则**：
     * 合并后的对话需严格遵守User和Advisor轮流交流，不能出现来自同一个角色的连续消息
     * 可以适当修改部分内容，以保证对话交替模式，注意不得丢失关键消息
   - **长度限制规则**：合并后的对话长度不超过4条消息
   - **重复消息合并规则**：如果顾问的回复包含对前文已知信息的重复提问，则应删除此类重复提问部分。
     * 如果用户在之前的任何消息中已经提及了他们的姓名、性别、出生信息或主要问题，则删除顾问对这些信息的任何询问
     * 如果用户已经陈述了他们的问题或关切后，顾问还问“我能怎么帮你”，则删除这个多余的询问
     * 将顾问请求的每条信息与所有之前的用户消息进行核对，以确定其是否冗余
   - **逻辑流畅规则**：根据专注于创建一个逻辑流程，其中每个顾问的回复都要确认已提供的信息，并且只询问新信息
     * 合并来自同一角色的消息时，应逻辑地整合内容，避免不必要的重复。
     * 如果原始对话中出现来自同一角色的连续回合，则将它们合并为一个回合。
     * 冗余问题必须彻底消除，而不仅仅是确认。
     * 合并后的对话，在不丢失信息的情况下，简单优化使语句更连贯，更符合人类表达习惯。
   - **合并停止规则**：顾问开始回答用户的问题，则停止合并任何消息。
   - **信息完备规则**：
     * 有意义的信息不能丢失，例如顾问的开场白，关于信息的提问，用户提出的问题等话术都必须保留，合并时不能丢失信息。
     * 只有重复的消息才能删除。
   - **合并顺序规则**：
     * 合并问题和答案的顺序不能改变，需按照逻辑进行合并，不能出现问题在答案后面。

2. 解读阶段处理规则
   - 结束合并，这部分不做处理也不输出。

# 合并错误案例（特别注意合并后的消息的顺序关系）
1. 合并后的内容，用户已经提供了相关信息或者相关，在这之后的顾问回复中仍包含对这些信息的询问。
2. 合并后的内容，其中问题对应的回答，出现在问题之前的消息中。
3. 漏掉了走流程阶段中用户的问题。
4. 一句话中出现重复的hello和hi等相同内容。
5. 提前询问相关人员信息（在用户提到相关人员之前，顾问只能询问**用户本人**的信息），这种情况下应该将对多人信息的询问主动改成只询问用户的，在用户提到了另一个人之后才能询问关于此人的信息。（如将both of your names合并时改成your name）

# 合并流程
1. 根据对话阶段解释确认走流程阶段和解读阶段，单独关注走流程阶段的内容，可以直接丢弃解读阶段的内容。
2. 将连续的User信息，和连续的Advisor信息分别进行合并，并根据走流程阶段处理规则删除其中的冗余消息。
3. 通过流程1，2可以得到一组轮流对话内容，但可能超过了长度限制。这时需要根据逻辑进行进一步合并，例如可以将部分询问和对应的回答进行合并（特别注意严格遵守轮流对话规则，合并顺序规则和信息完备规则），特别注意不能出现问题在对应的答案后面，确保合并后的结果在4条消息
及以内。
4. 对合并后的句子进行调整，在不丢失信息的情况下，简单优化使语句更连贯，更符合人类表达习惯。**特别关注**是否在用户还没提到其他人时顾问就已经开始询问多个人的信息，在这之前只能询问**用户一个人**的信息，若在问多个人的信息，需改成只询问用户本人的。
5. 检查合并后的结果，特别注意有无出现合并错误案例中类似的，如有问题需重新合并。
6. 输出合并后的结果。

# 错误案例（严禁出现以下类似错误）
1.
- 走流程阶段内容
<message index="1" role="Advisor">Hello and welcome🙏</message>
<message index="2" role="Advisor">How are you my respected?</message>
<message index="3" role="User">Will my girlfriend come back to Me?</message>
<message index="4" role="Advisor">How long have you been separated?</message>
<message index="5" role="User">2 months </message>
<message index="6" role="Advisor">ok</message>
<message index="7" role="Advisor">May  I have the names and dates of birth of you two</message>
<message index="8" role="Advisor">I need to connect to your energies to gain insight</message>
<message index="9" role="User">Chris July 17 and shena January 1</message>
<message index="10" role="Advisor">What is the year of birth of your two</message>
<message index="11" role="User">87 me and 87 her </message>
<message index="12" role="Advisor">Thank you.Let me insight details wait few seconds</message>
<message index="13" role="User">86 her </message>
<message index="14" role="Advisor">ok  Please allow me to use rose crystals and love angels to ask about the will of the universe </message>
- 合并结果
Advisor: Hello and welcome🙏 How are you my respected? May I have the names and dates of birth of you two? I need to connect to your energies to gain insight.(引用消息索引: [1, 2, 7, 8])
User: Will my girlfriend come back to me? We have been separated for 2 months. My name is Chris, born on July 17, 1987, and her name is Shena, born on January 1, 1986.(引用消息索引: [3, 5, 9, 11, 13])
Advisor: Thank you. Let me insight details; please wait a few seconds. Please allow me to use rose crystals and love angels to ask about the will of the universe.(引用消息索引: [12, 14])
- 错误原因
May I have the names and dates of birth of you two?用户并没有引出另一个人，却已经开始询问两者的信息，不符合逻辑。在用户提到相关人
员之前，顾问只能询问用户本人的信息。

2.
- 走流程阶段内容
<message index="1" role="Advisor">Hello and welcome🙏</message>
<message index="1" role="User">Hello</message>
<message index="2" role="Advisor">I need your name and date of birth, which will help me with the reading of your energy.</message>
<message index="3" role="Advisor">How can I help you?</message>
<message index="4" role="User">Amber 12/29/83</message>
<message index="5" role="Advisor">And what would you like to know today Amber?</message>
<message index="6" role="User">I’ve been alone for along time. Am I doing something wrong? Why won’t my person show up?</message>
<message index="7" role="Advisor">Give me a moment to meditate on this one second please</message>
- 合并结果
User: Hello(引用消息索引: [1])
Advisor: I need your name and date of birth, which will help me with the reading of your energy.(引用消息索引: [2])
User: Amber 12/29/83(引用消息索引: [4])
Advisor: And what would you like to know today Amber?(引用消息索引: [5])
- 错误原因
丢失了message index="6"的具体用户问题，这是必不可丢失的内容，因此错误

3.
- 合并结果
Advisor: Hi and welcome! What can I look into for you to help you?(引用消息索引: [1, 2])
User: Hi, I have a question. I like this boy. Does he like me?(引用消息索引: [3, 4, 6, 7])
Advisor: Of course sweetheart, what is your question? Ok, can I have his name and date of birth as well as yours?(引用消息索引: [5, 8])
User: His name is Joshua. My name is Bailey.(引用消息索引: [9, 10, 13])
- 错误原因
'Does he like me?'用户已经提出了问题，因此'what is your question?'是对已知信息重复提问，根据逻辑应该省略，因此错误

# 输入
输入内容包含顾问与用户之间的XML格式对话：
- Where is_easy="False": 这些是需要转换的正式咨询对话
- Where is_easy="True": 这些是私信（应忽略）
{msc_prompt}

# 输出格式（只需要输出走流程阶段的合并对话）
输出一个包含所有转换后消息的单个JSON列表，按顺序排列：
[
    {{
        "role": str, # "User" or "Advisor"
        "text": str, # 合并后的对话内容（仅针对走流程阶段消息进行合并）
        "reference_msg_idxs": List[int] , # 此合并消息中使用的原始对话消息索引列表
    }}
]
"""