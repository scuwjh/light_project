import string
import re
from typing import List

try:
    import torch
    import torch.nn.functional as F
    from torch import Tensor
except:
    import logging
    logging.warning("torch 相关库未安装，无法使用 Qwen3 Embedding 模型")


# ==================== 姓名抽取 ====================

_bert_name_pipeline = None


def get_bert_name_pipeline():
    """加载 bert-base-NER 模型，对姓名抽取场景做缓存。"""
    global _bert_name_pipeline

    if _bert_name_pipeline is None:
        try:
            from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
        except ImportError as exc:
            raise RuntimeError("transformers 未安装，无法进行姓名抽取") from exc

        model_path = '/data3/public/models/bert-base-NER'
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        model = AutoModelForTokenClassification.from_pretrained(model_path)
        _bert_name_pipeline = pipeline(
            task="ner",
            model=model,
            tokenizer=tokenizer,
            aggregation_strategy="simple"
        )

    return _bert_name_pipeline


def extract_person_names(text: str) -> List[str]:
    """
    使用 bert-base-NER 模型抽取文本中的姓名。

    Args:
        text: 输入文本

    Returns:
        List[str]: 去重后的姓名列表，按出现顺序排列
    """
    if not text or not text.strip():
        return []

    ner_pipeline = get_bert_name_pipeline()
    ner_results = ner_pipeline(text)

    names: List[str] = []
    seen = set()

    for entity in ner_results:
        label = (entity.get("entity_group") or entity.get("entity") or "").upper()
        if not label.startswith("PER"):
            continue

        raw_word = entity.get("word") or ""
        clean_word = raw_word.replace("##", "")
        clean_word = re.sub(r"\s+", " ", clean_word).strip()
        clean_word = clean_word.strip(string.punctuation + "“”'\"")

        if not clean_word:
            continue

        normalized = clean_word.lower()
        if normalized in seen:
            continue

        names.append(clean_word)
        seen.add(normalized)

    return names


# ==================== Qwen3 Embedding 模型相关 ====================

_qwen_model = None
_qwen_tokenizer = None


def get_qwen_embedding_model():
    """获取或加载 Qwen3 Embedding 模型（单例模式，避免重复加载）"""
    global _qwen_model, _qwen_tokenizer

    if _qwen_model is None or _qwen_tokenizer is None:
        from modelscope import AutoTokenizer, AutoModel
        model_path = '/data3/public/models/Qwen3-Embedding-4B'
        _qwen_tokenizer = AutoTokenizer.from_pretrained(model_path, padding_side='left')
        _qwen_model = AutoModel.from_pretrained(model_path).to("cuda:0")
        # 如果有GPU可以移到GPU上
        # _qwen_model = _qwen_model.cuda()

    return _qwen_model, _qwen_tokenizer


def last_token_pool(last_hidden_states, attention_mask):
    """从最后一个 token 提取 embedding"""
    left_padding = (attention_mask[:, -1].sum() == attention_mask.shape[0])
    if left_padding:
        return last_hidden_states[:, -1]
    else:
        sequence_lengths = attention_mask.sum(dim=1) - 1
        batch_size = last_hidden_states.shape[0]
        return last_hidden_states[torch.arange(batch_size, device=last_hidden_states.device), sequence_lengths]


def get_detailed_instruct(task_description: str, query: str) -> str:
    """构造带 task 的 prompt"""
    return f'Instruct: {task_description}\nQuery: {query}'


def compute_text_similarity_with_task(text1, text2, task_description, max_length=8192):
    """
    使用指定的 task 计算两个文本的相似度

    Args:
        text1, text2: 要比较的文本
        task_description: 任务描述
        max_length: 最大长度

    Returns:
        float: 相似度分数 (0-1)
    """
    model, tokenizer = get_qwen_embedding_model()

    # 使用 task instruction 包装 queries
    queries = [
        get_detailed_instruct(task_description, text1),
        get_detailed_instruct(task_description, text2)
    ]

    # Tokenize
    batch_dict = tokenizer(
        queries,
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="pt",
    )
    batch_dict.to(model.device)

    # 获取 embeddings
    with torch.no_grad():
        outputs = model(**batch_dict)
        embeddings = last_token_pool(outputs.last_hidden_state, batch_dict['attention_mask'])
        # normalize
        embeddings = F.normalize(embeddings, p=2, dim=1)

    # 计算相似度
    score = (embeddings[0] @ embeddings[1]).item()

    return score


def compute_text_similarity_multi_tasks(text1, text2):
    """
    使用多个 task 计算文本相似度

    Returns:
        dict: 包含各个 task 的相似度分数
    """
    tasks = {
        "semantic_similarity": "Compare the semantic similarity between two texts",
        "lexical_overlap": "Find obvious word-level overlap and repetition between two texts, focusing on lexical similarity rather than semantic meaning",
        "entity_behavior_consistency": "Detect whether two texts mention the same entities AND describe similar actions, behaviors, or emotions about those entities. Texts mentioning the same entity but with opposite behaviors (like 'loves you' vs 'hates you') should be considered different",
    }

    results = {}
    for task_name, task_desc in tasks.items():
        score = compute_text_similarity_with_task(text1, text2, task_desc)
        results[task_name] = score

    return results


# ==================== ES Reply Badcase 过滤 ====================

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
                    return (True, f"夹杂短句: '{sentences[i]}'")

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
                    return (True, f"连续重复: '{' '.join(phrase1)}'")

    # --- 检查 3: 连字符连接的长句 ---
    # 检测连字符连接单词的模式，如 word1-word2-word3-word4...
    hyphen_connected_pattern = re.findall(r'\b\w+-\w+(?:-\w+)*\b', text)
    
    for pattern in hyphen_connected_pattern:
        # 计算这个连字符串中的单词数量
        words_in_pattern = pattern.split('-')
        # 如果一个连字符串包含5个或更多单词，认为是badcase
        if len(words_in_pattern) >= 5:
            return (True, f"连字符长串: '{pattern}' (包含{len(words_in_pattern)}个单词)")
    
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


if __name__ == "__main__":
    texts = "i am-sure-he-will-be-more-understanding-and-loving-to-you-don't-give-up-on-this-connection-because-the-good-days-awaiting-for-you-in-near-future-but-at-moment-things-have-tough-going"
    res = filter_es_reply_badcase(texts)
    print(res)
