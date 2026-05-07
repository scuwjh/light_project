#!/usr/bin/env python3
"""
共情数据分析脚本
1. 合并多个标注文件并统一标签格式
2. 使用情绪分类模型分析用户情绪与人工标注的相关性
"""

import os
import sys
import json
import click
import random
import datetime
from collections import Counter, defaultdict
import numpy as np
from tqdm import tqdm
from pytools.cli import script
from pytools.tools import cprint

# 设置随机种子
random.seed(42)
np.random.seed(42)


def normalize_empathy_label(label, source_file):
    """
    统一不同文件的共情标签格式
    需要共情 -> 共情
    其他（连续共情、用户情绪中性、非共情最佳时机等） -> 非共情
    """
    if not label:
        return "非共情"
    
    label = str(label).strip()
    
    # 需要共情的情况
    if "需要共情" in label:
        return "共情"
    
    # 其他情况都归为非共情
    return "非共情"


def extract_empathy_label(item, filename):
    """从不同格式的数据中提取共情标签"""
    label = None
    
    # empathy_2clf_401.jsonl - annotation.empathy_need
    if 'annotation' in item and isinstance(item['annotation'], dict) and 'empathy_need' in item['annotation']:
        label = item['annotation']['empathy_need']
    
    # empathy_sft_annotations_project_422.jsonl - empathy_need (顶层)
    if label is None and 'empathy_need' in item:
        label = item['empathy_need']
    
    # empathy_ctx_3clf_381.jsonl, empathy_ctx_3clf_380.jsonl - empathy_priority
    if label is None and 'empathy_priority' in item:
        label = item['empathy_priority']
    
    if label is None:
        cprint(f"无法从文件 {filename} 中提取标签: {list(item.keys())}", style="yellow")
        return "非共情"
    
    return normalize_empathy_label(label, filename)


def extract_user_messages(msc_dict):
    """提取用户的消息"""
    user_messages = []
    
    if not msc_dict:
        return user_messages
    
    for msg in msc_dict:
        # 检查不同的格式
        if isinstance(msg, dict):
            # 格式1: {"from_user": true/false, "text": "..."}
            if 'from_user' in msg and msg['from_user']:
                user_messages.append(msg['text'])
            # 格式2: {"author": "User", "text": "..."}
            elif 'author' in msg and msg['author'] == 'User':
                user_messages.append(msg['text'])
    
    return user_messages


def get_last_n_user_messages(msc_dict, n=3):
    """获取用户最后n句话"""
    user_messages = extract_user_messages(msc_dict)
    return user_messages[-n:] if len(user_messages) >= n else user_messages


@script.command("merge-data")
@click.argument("output_file")
@click.option("--data-dir", default="label_tmp", help="标注数据目录")
@click.option("--max-samples", default=None, type=int, help="最大样本数量")
def merge_data(output_file, data_dir, max_samples):
    """
    合并四个标注文件并统一标签格式
    
    OUTPUT_FILE: 输出合并后的JSONL文件路径
    """
    cprint(f"开始合并共情标注数据...", style="green")
    
    # 四个输入文件
    input_files = [
        "empathy_2clf_401.jsonl",
        "empathy_sft_annotations_project_422.jsonl", 
        "empathy_ctx_3clf_381.jsonl",
        "empathy_ctx_3clf_380.jsonl"
    ]
    
    merged_data = []
    label_stats = Counter()
    
    for filename in input_files:
        filepath = os.path.join(data_dir, filename)
        
        if not os.path.exists(filepath):
            cprint(f"文件不存在: {filepath}", style="red")
            continue
        
        cprint(f"处理文件: {filename}", style="cyan")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    item = json.loads(line.strip())
                    
                    # 提取共情标签
                    empathy_label = extract_empathy_label(item, filename)
                    label_stats[empathy_label] += 1
                    
                    # 提取用户最后3句话
                    msc_dict = item.get('msc_dict', [])
                    last_3_messages = get_last_n_user_messages(msc_dict, 3)
                    
                    # 构造统一格式的数据
                    unified_item = {
                        'task_id': item.get('task_id'),
                        'source_file': filename,
                        'msc_dict': msc_dict,
                        'last_3_user_messages': last_3_messages,
                        'empathy_label': empathy_label,
                        'original_annotation': {
                            'annotation': item.get('annotation'),
                            'empathy_need': item.get('empathy_need'),
                            'empathy_priority': item.get('empathy_priority'),
                            'notes': item.get('notes')
                        }
                    }
                    
                    merged_data.append(unified_item)
                    
                except Exception as e:
                    cprint(f"处理文件 {filename} 第 {line_num} 行时出错: {e}", style="red")
                    continue
    
    # 随机打乱数据
    random.shuffle(merged_data)
    
    # 限制样本数量
    if max_samples and len(merged_data) > max_samples:
        merged_data = merged_data[:max_samples]
        cprint(f"限制样本数量为: {max_samples}", style="yellow")
    
    # 保存合并后的数据
    cprint(f"保存合并数据到: {output_file}", style="green")
    with open(output_file, 'w', encoding='utf-8') as f:
        for item in merged_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    # 计算最终数据的标签分布
    final_label_stats = Counter([item['empathy_label'] for item in merged_data])
    
    # 输出统计信息
    cprint(f"\n数据合并完成!", style="green")
    cprint(f"总样本数: {len(merged_data)}", style="blue")
    cprint(f"标签分布:", style="blue")
    for label, count in final_label_stats.items():
        cprint(f"  {label}: {count} ({count/len(merged_data)*100:.1f}%)", style="blue")


def simple_emotion_analysis(text):
    """
    简单的基于关键词的情绪分析
    返回格式与HuggingFace模型兼容
    """
    text = text.lower()
    
    # 负面情绪关键词
    negative_keywords = [
        'sad', 'hurt', 'pain', 'cry', 'worry', 'fear', 'angry', 'mad', 'upset', 'depressed',
        'anxious', 'scared', 'confused', 'lost', 'lonely', 'broken', 'devastated', 'heartbroken',
        '伤心', '痛苦', '难过', '哭', '担心', '害怕', '生气', '愤怒', '沮丧', '抑郁',
        '焦虑', '恐惧', '困惑', '迷茫', '孤独', '心碎', '绝望', '受伤'
    ]
    
    # 正面情绪关键词  
    positive_keywords = [
        'happy', 'joy', 'love', 'excited', 'glad', 'grateful', 'thankful', 'wonderful',
        'amazing', 'great', 'good', 'excellent', 'perfect', 'beautiful',
        '开心', '快乐', '高兴', '兴奋', '感激', '感谢', '棒', '好', '很好', '完美', '美好'
    ]
    
    negative_count = sum(1 for word in negative_keywords if word in text)
    positive_count = sum(1 for word in positive_keywords if word in text)
    
    if negative_count > positive_count:
        return [
            {'label': 'negative', 'score': 0.8},
            {'label': 'positive', 'score': 0.2}
        ]
    elif positive_count > negative_count:
        return [
            {'label': 'positive', 'score': 0.8},
            {'label': 'negative', 'score': 0.2}
        ]
    else:
        return [
            {'label': 'neutral', 'score': 0.6},
            {'label': 'positive', 'score': 0.2},
            {'label': 'negative', 'score': 0.2}
        ]


@script.command("analyze-emotion")
@click.argument("merged_file")
@click.option("--model-name", default="IDEA-CCNL/Erlangshen-Roberta-330M-Sentiment", 
              help="HuggingFace情绪分类模型名称")
@click.option("--output-file", default="emotion_analysis_results.jsonl", help="分析结果输出文件")
@click.option("--batch-size", default=32, type=int, help="批处理大小")
@click.option("--max-samples", default=None, type=int, help="最大分析样本数")
@click.option("--use-simple", is_flag=True, help="使用简单的关键词情绪分析")
def analyze_emotion(merged_file, model_name, output_file, batch_size, max_samples, use_simple):
    """
    使用情绪分类模型分析用户最后3句话的情绪，并计算与人工标注的相关性
    
    MERGED_FILE: 合并后的数据文件路径
    """
    cprint("开始情绪分析...", style="green")
    
    if use_simple:
        cprint("使用简单关键词情绪分析", style="cyan")
        classifier = None
    else:
        try:
            from transformers import pipeline, AutoTokenizer, AutoModelForSequenceClassification
            import torch
        except ImportError:
            cprint("请安装transformers库: pip install transformers torch", style="red")
            cprint("将使用简单关键词情绪分析", style="yellow")
            use_simple = True
            classifier = None
        
        if not use_simple:
            cprint(f"尝试加载模型: {model_name}", style="cyan")
            
            # 检查CUDA可用性
            device = 0 if torch.cuda.is_available() else -1
            if device == 0:
                cprint("使用GPU进行推理", style="green")
            else:
                cprint("使用CPU进行推理", style="yellow")
            
            # 设置代理环境变量
            os.environ['HTTP_PROXY'] = 'http://127.0.0.1:7890'
            os.environ['HTTPS_PROXY'] = 'http://127.0.0.1:7890'
            
            # 尝试加载本地模型或在线模型
            classifier = None
            model_paths = [
                "/data3/public/models/twitter-roberta-base-sentiment-latest",  # 本地英文情绪模型
                "/data3/public/models/multilingual-sentiment-analysis",  # 本地多语言情绪模型
                f"/data3/public/models/{model_name}",  # 指定的本地模型路径
                model_name,  # HuggingFace模型名
                "IDEA-CCNL/Erlangshen-Roberta-330M-Sentiment",  # 备选中文模型
                "uer/roberta-base-finetuned-dianping-chinese"  # 另一个中文模型
            ]
            
            for model_path in model_paths:
                try:
                    cprint(f"尝试加载模型: {model_path}", style="cyan")
                    classifier = pipeline(
                        "text-classification",
                        model=model_path,
                        device=device,
                        return_all_scores=True
                    )
                    cprint(f"模型加载成功: {model_path}", style="green")
                    break
                except Exception as e:
                    cprint(f"模型加载失败: {model_path} - {e}", style="red")
                    continue
            
            if classifier is None:
                cprint("所有模型加载失败，将使用简单关键词情绪分析", style="yellow")
                use_simple = True
    
    # 读取合并数据
    cprint(f"读取数据文件: {merged_file}", style="cyan")
    data = []
    with open(merged_file, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line.strip()))
    
    if max_samples and len(data) > max_samples:
        data = data[:max_samples]
        cprint(f"限制分析样本数为: {max_samples}", style="yellow")
    
    cprint(f"总共分析 {len(data)} 个样本", style="blue")
    
    # 准备情绪分析数据
    texts_to_analyze = []
    valid_indices = []
    
    for i, item in enumerate(data):
        last_messages = item.get('last_3_user_messages', [])
        if last_messages:
            # 将用户最后3句话合并为一个文本
            combined_text = " ".join(last_messages)
            texts_to_analyze.append(combined_text)
            valid_indices.append(i)
    
    cprint(f"有效文本数量: {len(texts_to_analyze)}", style="blue")
    
    # 批量进行情绪分析
    emotion_results = []
    
    cprint("开始情绪分析...", style="cyan")
    
    if use_simple or classifier is None:
        # 使用简单关键词分析
        for text in tqdm(texts_to_analyze, desc="简单情绪分析进度"):
            try:
                result = simple_emotion_analysis(text)
                emotion_results.append(result)
            except Exception as e:
                cprint(f"简单分析失败: {e}", style="red")
                emotion_results.append(None)
    else:
        # 使用HuggingFace模型
        for i in tqdm(range(0, len(texts_to_analyze), batch_size), desc="模型情绪分析进度"):
            batch_texts = texts_to_analyze[i:i+batch_size]
            try:
                batch_results = classifier(batch_texts)
                emotion_results.extend(batch_results)
            except Exception as e:
                cprint(f"批次 {i//batch_size + 1} 分析失败: {e}", style="red")
                # 添加空结果占位
                emotion_results.extend([None] * len(batch_texts))
    
    # 分析结果并计算相关性
    results = []
    emotion_to_empathy = defaultdict(list)
    
    for i, valid_idx in enumerate(valid_indices):
        item = data[valid_idx]
        emotion_result = emotion_results[i] if i < len(emotion_results) else None
        
        result_item = {
            'task_id': item['task_id'],
            'source_file': item['source_file'],
            'last_3_user_messages': item['last_3_user_messages'],
            'empathy_label': item['empathy_label'],
            'emotion_analysis': emotion_result
        }
        
        # 提取主要情绪
        if emotion_result:
            primary_emotion = max(emotion_result, key=lambda x: x['score'])
            result_item['primary_emotion'] = primary_emotion['label']
            result_item['primary_emotion_score'] = primary_emotion['score']
            
            # 收集情绪和共情标签的对应关系
            emotion_to_empathy[primary_emotion['label']].append(item['empathy_label'])
        else:
            result_item['primary_emotion'] = None
            result_item['primary_emotion_score'] = 0.0
        
        results.append(result_item)
    
    # 保存详细结果
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')
    
    # 计算相关性统计
    cprint(f"\n情绪分析完成!", style="green")
    cprint(f"结果保存到: {output_file}", style="green")
    
    # 情绪与共情标签的分布统计
    cprint(f"\n情绪与共情标签相关性分析:", style="blue")
    
    for emotion, empathy_labels in emotion_to_empathy.items():
        empathy_counter = Counter(empathy_labels)
        total = len(empathy_labels)
        
        cprint(f"\n{emotion} (总数: {total}):", style="cyan")
        for empathy, count in empathy_counter.items():
            percentage = count / total * 100
            cprint(f"  {empathy}: {count} ({percentage:.1f}%)", style="white")
    
    # 计算整体相关性指标
    correct_predictions = 0
    total_predictions = 0
    
    # 简单的情绪-共情映射规则（可以根据实际情况调整）
    emotion_empathy_mapping = {
        'sadness': '共情',
        'fear': '共情', 
        'anger': '共情',
        'disgust': '共情',
        'surprise': '非共情',
        'joy': '非共情',
        'love': '非共情',
        'optimism': '非共情',
        # 中文情绪标签
        'negative': '共情',
        'positive': '非共情'
    }
    
    for result in results:
        if result['primary_emotion']:
            predicted_empathy = emotion_empathy_mapping.get(
                result['primary_emotion'].lower(), '非共情'
            )
            actual_empathy = result['empathy_label']
            
            if predicted_empathy == actual_empathy:
                correct_predictions += 1
            total_predictions += 1
    
    if total_predictions > 0:
        accuracy = correct_predictions / total_predictions * 100
        cprint(f"\n基于简单映射规则的准确率: {accuracy:.1f}% ({correct_predictions}/{total_predictions})", 
               style="green")
    
    cprint(f"\n分析完成! 详细结果请查看: {output_file}", style="green")


@script.command("generate-report")
@click.argument("emotion_results_file")
@click.option("--output-file", default="empathy_emotion_correlation_report.md", help="分析报告输出文件")
def generate_report(emotion_results_file, output_file):
    """
    基于情绪分析结果生成详细的相关性分析报告
    
    EMOTION_RESULTS_FILE: 情绪分析结果文件路径
    """
    cprint(f"开始生成分析报告...", style="green")
    
    # 读取分析结果
    results = []
    with open(emotion_results_file, 'r', encoding='utf-8') as f:
        for line in f:
            results.append(json.loads(line.strip()))
    
    # 统计各种数据
    emotion_to_empathy = defaultdict(list)
    empathy_to_emotion = defaultdict(list)
    source_file_stats = defaultdict(lambda: {'total': 0, '共情': 0, '非共情': 0})
    
    for result in results:
        if result['primary_emotion']:
            emotion = result['primary_emotion']
            empathy = result['empathy_label']
            source = result['source_file']
            
            emotion_to_empathy[emotion].append(empathy)
            empathy_to_emotion[empathy].append(emotion)
            
            source_file_stats[source]['total'] += 1
            source_file_stats[source][empathy] += 1
    
    # 生成Markdown报告
    report_lines = [
        "# 共情标注与情绪分析相关性报告",
        "",
        f"**分析时间**: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**总样本数**: {len(results)}",
        "",
        "## 1. 整体统计",
        ""
    ]
    
    # 情绪分布统计
    emotion_counts = Counter([r['primary_emotion'] for r in results if r['primary_emotion']])
    empathy_counts = Counter([r['empathy_label'] for r in results])
    
    report_lines.extend([
        "### 情绪分布",
        "",
        "| 情绪类别 | 数量 | 占比 |",
        "|---------|------|------|"
    ])
    
    for emotion, count in emotion_counts.most_common():
        percentage = count / len(results) * 100
        report_lines.append(f"| {emotion} | {count} | {percentage:.1f}% |")
    
    report_lines.extend([
        "",
        "### 共情标签分布",
        "",
        "| 共情标签 | 数量 | 占比 |",
        "|---------|------|------|"
    ])
    
    for empathy, count in empathy_counts.most_common():
        percentage = count / len(results) * 100
        report_lines.append(f"| {empathy} | {count} | {percentage:.1f}% |")
    
    # 情绪与共情的交叉分析
    report_lines.extend([
        "",
        "## 2. 情绪与共情标签交叉分析",
        "",
        "### 各情绪类别的共情标签分布",
        ""
    ])
    
    for emotion in sorted(emotion_to_empathy.keys()):
        empathy_counter = Counter(emotion_to_empathy[emotion])
        total = len(emotion_to_empathy[emotion])
        
        report_lines.extend([
            f"#### {emotion.upper()} (总数: {total})",
            "",
            "| 共情标签 | 数量 | 占比 |",
            "|---------|------|------|"
        ])
        
        for empathy, count in empathy_counter.most_common():
            percentage = count / total * 100
            report_lines.append(f"| {empathy} | {count} | {percentage:.1f}% |")
        
        report_lines.append("")
    
    # 计算相关性指标
    report_lines.extend([
        "## 3. 相关性指标",
        "",
        "### 基于规则的预测准确率",
        ""
    ])
    
    # 简单映射规则准确率
    correct_predictions = 0
    total_predictions = 0
    
    emotion_empathy_mapping = {
        'negative': '共情',
        'positive': '非共情',
        'neutral': '非共情'  # 中性情绪更倾向于非共情
    }
    
    confusion_matrix = defaultdict(lambda: defaultdict(int))
    
    for result in results:
        if result['primary_emotion']:
            predicted_empathy = emotion_empathy_mapping.get(
                result['primary_emotion'], '非共情'
            )
            actual_empathy = result['empathy_label']
            
            confusion_matrix[actual_empathy][predicted_empathy] += 1
            
            if predicted_empathy == actual_empathy:
                correct_predictions += 1
            total_predictions += 1
    
    accuracy = correct_predictions / total_predictions * 100 if total_predictions > 0 else 0
    
    report_lines.extend([
        f"**整体准确率**: {accuracy:.1f}% ({correct_predictions}/{total_predictions})",
        "",
        "### 混淆矩阵",
        "",
        "| 实际\\预测 | 共情 | 非共情 |",
        "|----------|------|-------|"
    ])
    
    for actual in ['共情', '非共情']:
        predicted_counts = [confusion_matrix[actual]['共情'], confusion_matrix[actual]['非共情']]
        report_lines.append(f"| {actual} | {predicted_counts[0]} | {predicted_counts[1]} |")
    
    # 数据源分析
    report_lines.extend([
        "",
        "## 4. 数据源分析",
        "",
        "| 数据源 | 总数 | 共情 | 非共情 | 共情比例 |",
        "|-------|------|------|-------|---------|"
    ])
    
    for source, stats in source_file_stats.items():
        empathy_ratio = stats['共情'] / stats['total'] * 100 if stats['total'] > 0 else 0
        report_lines.append(
            f"| {source} | {stats['total']} | {stats['共情']} | {stats['非共情']} | {empathy_ratio:.1f}% |"
        )
    
    # 关键发现
    negative_empathy_ratio = len([e for e in emotion_to_empathy['negative'] if e == '共情']) / len(emotion_to_empathy['negative']) * 100
    positive_empathy_ratio = len([e for e in emotion_to_empathy['positive'] if e == '共情']) / len(emotion_to_empathy['positive']) * 100
    
    report_lines.extend([
        "",
        "## 5. 关键发现",
        "",
        f"1. **负面情绪与共情需求的关系**: 在检测到负面情绪的对话中，{negative_empathy_ratio:.1f}%需要共情回应",
        f"2. **正面情绪与共情需求的关系**: 在检测到正面情绪的对话中，{positive_empathy_ratio:.1f}%需要共情回应",
        f"3. **情绪检测的有效性**: 使用情绪分类器预测共情需求的准确率为{accuracy:.1f}%",
        "",
        "## 6. 结论与建议",
        "",
        "- 负面情绪是预测共情需求的重要指标",
        "- 单纯基于情绪极性的规则可以达到一定的预测效果",
        "- 中性情绪的对话需要更细致的分析来判断是否需要共情",
        "- 建议结合更多语义特征来提升预测准确率"
    ])
    
    # 保存报告
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report_lines))
    
    cprint(f"分析报告已保存到: {output_file}", style="green")
    
    # 输出关键统计信息
    cprint(f"\n关键统计信息:", style="blue")
    cprint(f"  总样本数: {len(results)}", style="blue")
    cprint(f"  准确率: {accuracy:.1f}%", style="blue")
    cprint(f"  负面情绪共情比例: {negative_empathy_ratio:.1f}%", style="blue")
    cprint(f"  正面情绪共情比例: {positive_empathy_ratio:.1f}%", style="blue")


if __name__ == "__main__":
    script()