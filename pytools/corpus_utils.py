import re
import emoji
import string
import difflib
import hanzidentifier


from . import tools, psychic_tool


def filter_yes_begin_sentence(msc_dict, strategy_tag, candidate) -> bool:
    """
    过滤 yes开头的句子, -> True 表示可以过滤 False 表示不能过滤
    """
    if not candidate.lower().strip().startswith('yes'):
        return False
    if strategy_tag in ['A1.4', 'A4.1', 'A4.2', 'A2.2']:
        return True
    if strategy_tag in ['A3.1', 'A2.1', 'A2.5', 'A5.1']:
        return False
    # last sentence is question
    user_msc = [i['text'] for i in msc_dict if i['from_user'] and tools.sentence_is_question(i['text'])]

    # 这些提问之后的yes 可以直接毙掉
    forbid_words = ['when', 'why', 'how', 'what', 'who']
    only_contain_forbid_word = True
    for text in user_msc:
        if not any([i in text.lower() for i in forbid_words]):
            only_contain_forbid_word = False
            break
    if only_contain_forbid_word:
        return True
    return False


def filter_es_badcase_factory(text) -> tuple[bool, str]:
    """
    es 相关的badcase
    """

    is_bad, reason = filter_es_reply_badcase(text)
    if is_bad:
        return is_bad, reason

    emoji_count = emoji.emoji_count(text, unique=False)
    if emoji_count >= 2:
        return True, 'emoji_count > 2'

    pattern = r'(?<!\w)[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z_][a-zA-Z0-9_]*)*(?!\w)'
    matches = re.findall(pattern, text)
    matches = [i for i in matches if i]
    if matches:
        return True, 'contain var type text'

    is_bad, case_type = psychic_tool.judge_text_badcase_type(text)
    if is_bad:
        return is_bad, case_type
    if repeat_wrods := psychic_tool.sentence_contain_repeat_words(text, 4, 3):
        return True, f"repeat 4 words > 3: {repeat_wrods}"
    elif repeat_wrods := psychic_tool.sentence_contain_repeat_words(text, 3, 3):
        return True, f"repeat 3 words > 3: {repeat_wrods}"
    return False, ""



def filter_es_reply_badcase(text):
    """
    检查多种特定的不良文本模式:
    1. 在两个较长的句子之间夹杂一个短句(<= 3个单词)。
    2. 一个短语(2-4个单词)的连续重复。
    3. 连字符连接的长句子(缺少适当标点符号)。
    返回一个元组 (is_badcase, reason)。
    """
    
    # --- 检查 1: 夹杂的短句 ---
    # 作为短句时要忽略的常见填充词。
    filler_words = {'dear', 'honey', 'sweetie', 'love', 'darling', 'ok', 'okay'}
    
    # 将文本拆分为句子
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())

    if hanzidentifier.has_chinese(text):
        return True, 'contain chinese'
    
    if len(sentences) >= 3:
        word_counts = []
        cleaned_sentences = []
        for s in sentences:
            # 清理句子并计算单词数
            clean_s = s.translate(str.maketrans('', '', string.punctuation)).lower().strip()
            if clean_s:
                cleaned_sentences.append(clean_s)
                word_counts.append(len(clean_s.split()))

        for i in range(1, len(word_counts) - 1):
            # 模式: 长 -> 短 -> 长
            if word_counts[i-1] > 3 and word_counts[i] <= 3 and word_counts[i+1] > 3:
                # 检查短句是否只是一个填充词
                short_sentence_words = set(cleaned_sentences[i].split())
                if not (short_sentence_words & filler_words):
                    return (True, f"夹杂短句")

    # --- 检查 2: 连续重复 ---
    words = text.lower().translate(str.maketrans('', '', string.punctuation)).split()
    
    if len(words) > 3: 
        for n in range(4, 1, -1):
            if len(words) < 2 * n:
                continue
            for i in range(len(words) - 2 * n + 1):
                phrase1 = words[i:i+n]
                phrase2 = words[i+n:i+2*n]
                if phrase1 == phrase2:
                    return (True, f"连续重复 {" ".join(phrase1)}")
                    # return (True, f"连续重复")

    # --- 检查 3: 连字符连接的长句 ---
    # 检测连字符连接单词的模式，如 word1-word2-word3-word4...
    hyphen_connected_pattern = re.findall(r'\b\w+-\w+(?:-\w+)*\b', text)
    
    for pattern in hyphen_connected_pattern:
        # 计算这个连字符串中的单词数量
        words_in_pattern = pattern.split('-')
        # 如果一个连字符串包含5个或更多单词，认为是badcase
        if len(words_in_pattern) >= 5:
            return (True, f"连字符长串")
    
    # 额外检查：整体连字符密度
    total_hyphens = text.count('-')
    total_words = len(text.split())
    if total_hyphens >= 8 and total_words > 15:
        # 检查是否大部分单词都通过连字符连接
        hyphen_density = total_hyphens / total_words
        if hyphen_density > 0.4:  # 40%以上的连字符密度
            return (True, f"整体连字符密度过高: {hyphen_density:.2f}")

    # --- 现有检查 ---
    if "—" in text:
        return (True, "包含 '—'")

    return (False, None)


def filter_repeat_es_reply_badcase(msc_dict, candidate):
    for i in msc_dict[:-3:-1]:
        similarity = difflib.SequenceMatcher(None, candidate, i['text']).ratio()
        if similarity > 0.8:
            return True
    return False