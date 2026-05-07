#!/usr/bin/env python3
"""
共情分类准确率分析脚本
分析原始标签与人工标注的一致性
"""

import json
import click
from collections import defaultdict, Counter


def load_annotations(file_path):
    """加载标注数据"""
    annotations = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                annotations.append(json.loads(line.strip()))
    return annotations


def map_original_label(res_value):
    """将原始标签映射为标准格式"""
    return '需要共情' if res_value == 'True' else '非共情场景'


def calculate_metrics(tp, fp, fn, tn):
    """计算精确率、召回率、F1分数"""
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
    return precision, recall, f1


def analyze_accuracy(annotations_file):
    """分析标注准确率"""
    
    # 加载数据
    annotations = load_annotations(annotations_file)
    print(f"📊 总标注数据: {len(annotations)} 条")
    
    # 统计原始标签分布
    original_labels = [item['res_value'] for item in annotations]
    original_stats = Counter(original_labels)
    print(f"\n🤖 原始AI标签分布:")
    print(f"  True (需要共情): {original_stats['True']} 条 ({original_stats['True']/len(annotations)*100:.1f}%)")
    print(f"  False (不需要共情): {original_stats['False']} 条 ({original_stats['False']/len(annotations)*100:.1f}%)")
    
    # 统计人工标注分布
    human_labels = [item['annotation']['empathy_need'] for item in annotations]
    human_stats = Counter(human_labels)
    print(f"\n👨‍💻 人工标注分布:")
    for label, count in human_stats.items():
        print(f"  {label}: {count} 条 ({count/len(annotations)*100:.1f}%)")
    
    # 计算混淆矩阵
    confusion_matrix = defaultdict(lambda: defaultdict(int))
    correct_predictions = 0
    
    for item in annotations:
        original = map_original_label(item['res_value'])  
        human = item['annotation']['empathy_need']
        
        confusion_matrix[original][human] += 1
        
        if original == human:
            correct_predictions += 1
    
    # 显示混淆矩阵
    print(f"\n📋 混淆矩阵:")
    print(f"                     人工标注 →")
    print(f"原始AI标签 ↓      需要共情  非共情场景  总计")
    emp_total = confusion_matrix['需要共情']['需要共情'] + confusion_matrix['需要共情']['非共情场景']
    no_emp_total = confusion_matrix['非共情场景']['需要共情'] + confusion_matrix['非共情场景']['非共情场景']
    print(f"需要共情        {confusion_matrix['需要共情']['需要共情']:8d}  {confusion_matrix['需要共情']['非共情场景']:8d}   {emp_total:4d}")
    print(f"非共情场景      {confusion_matrix['非共情场景']['需要共情']:8d}  {confusion_matrix['非共情场景']['非共情场景']:8d}   {no_emp_total:4d}")
    emp_col_total = confusion_matrix['需要共情']['需要共情'] + confusion_matrix['非共情场景']['需要共情']
    no_emp_col_total = confusion_matrix['需要共情']['非共情场景'] + confusion_matrix['非共情场景']['非共情场景']
    print(f"总计            {emp_col_total:8d}  {no_emp_col_total:8d}   {len(annotations):4d}")
    
    # 计算各类指标
    total = len(annotations)
    overall_accuracy = correct_predictions / total
    
    # 需要共情类别的指标
    tp_empathy = confusion_matrix['需要共情']['需要共情'] 
    fp_empathy = confusion_matrix['非共情场景']['需要共情']
    fn_empathy = confusion_matrix['需要共情']['非共情场景']
    tn_empathy = confusion_matrix['非共情场景']['非共情场景']
    
    precision_empathy, recall_empathy, f1_empathy = calculate_metrics(tp_empathy, fp_empathy, fn_empathy, tn_empathy)
    
    # 非共情场景类别的指标  
    tp_no_empathy = confusion_matrix['非共情场景']['非共情场景']
    fp_no_empathy = confusion_matrix['需要共情']['非共情场景'] 
    fn_no_empathy = confusion_matrix['非共情场景']['需要共情']
    tn_no_empathy = confusion_matrix['需要共情']['需要共情']
    
    precision_no_empathy, recall_no_empathy, f1_no_empathy = calculate_metrics(tp_no_empathy, fp_no_empathy, fn_no_empathy, tn_no_empathy)
    
    print(f"\n📈 分类性能指标:")
    print(f"总体准确率: {overall_accuracy:.3f} ({correct_predictions}/{total})")
    print(f"")
    print(f"📍 需要共情类别:")
    print(f"  精确率 (Precision): {precision_empathy:.3f}")
    print(f"  召回率 (Recall):    {recall_empathy:.3f}") 
    print(f"  F1分数:             {f1_empathy:.3f}")
    print(f"")
    print(f"📍 非共情场景类别:")
    print(f"  精确率 (Precision): {precision_no_empathy:.3f}")
    print(f"  召回率 (Recall):    {recall_no_empathy:.3f}")
    print(f"  F1分数:             {f1_no_empathy:.3f}")
    print(f"")
    
    # 宏平均
    macro_precision = (precision_empathy + precision_no_empathy) / 2
    macro_recall = (recall_empathy + recall_no_empathy) / 2  
    macro_f1 = (f1_empathy + f1_no_empathy) / 2
    
    print(f"📊 宏平均 (Macro Average):")
    print(f"  精确率: {macro_precision:.3f}")
    print(f"  召回率: {macro_recall:.3f}")
    print(f"  F1分数: {macro_f1:.3f}")
    
    # 错误分析
    print(f"\n🔍 错误分类案例分析:")
    
    false_positive_empathy = []  # AI判断不需要共情，人工判断需要共情 
    false_negative_empathy = []  # AI判断需要共情，人工判断不需要共情
    
    for item in annotations:
        original = map_original_label(item['res_value'])  
        human = item['annotation']['empathy_need']
        
        if original != human:
            if original == '需要共情' and human == '非共情场景':
                false_negative_empathy.append(item)
            elif original == '非共情场景' and human == '需要共情':
                false_positive_empathy.append(item)
    
    print(f"AI判断需要共情，人工判断非共情 (假正例): {len(false_negative_empathy)} 条")
    print(f"AI判断非共情，人工判断需要共情 (假负例): {len(false_positive_empathy)} 条")
    
    return {
        'total_samples': len(annotations),
        'accuracy': overall_accuracy,
        'empathy_precision': precision_empathy,
        'empathy_recall': recall_empathy,
        'empathy_f1': f1_empathy,
        'no_empathy_precision': precision_no_empathy,
        'no_empathy_recall': recall_no_empathy,
        'no_empathy_f1': f1_no_empathy,
        'macro_precision': macro_precision,
        'macro_recall': macro_recall,
        'macro_f1': macro_f1,
        'confusion_matrix': dict(confusion_matrix),
        'false_positive_cases': false_positive_empathy,
        'false_negative_cases': false_negative_empathy
    }


def show_error_cases(annotations_file, max_cases=5):
    """显示错误分类的具体案例"""
    annotations = load_annotations(annotations_file)
    
    false_positive_empathy = []  # AI判断不需要共情，人工判断需要共情 
    false_negative_empathy = []  # AI判断需要共情，人工判断不需要共情
    
    for item in annotations:
        original = map_original_label(item['res_value'])  
        human = item['annotation']['empathy_need']
        
        if original != human:
            if original == '需要共情' and human == '非共情场景':
                false_negative_empathy.append(item)
            elif original == '非共情场景' and human == '需要共情':
                false_positive_empathy.append(item)
    
    print(f"\n🚨 AI判断需要共情，人工判断非共情的案例 (共{len(false_negative_empathy)}条，显示前{min(max_cases, len(false_negative_empathy))}条):")
    print("="*80)
    
    for i, case in enumerate(false_negative_empathy[:max_cases]):
        print(f"\n案例 {i+1} (Task ID: {case['task_id']}):")
        
        # 显示最后几句对话
        msc_list = case['msc_list'][-3:]  # 只显示最后3句
        for msg in msc_list:
            author = msg['author']
            text = msg['text']
            print(f"  {author}: {text}")
        
        notes = case['annotation'].get('notes', '')
        if notes:
            print(f"  标注备注: {notes}")
    
    print(f"\n🚨 AI判断非共情，人工判断需要共情的案例 (共{len(false_positive_empathy)}条，显示前{min(max_cases, len(false_positive_empathy))}条):")
    print("="*80)
    
    for i, case in enumerate(false_positive_empathy[:max_cases]):
        print(f"\n案例 {i+1} (Task ID: {case['task_id']}):")
        
        # 显示最后几句对话
        msc_list = case['msc_list'][-3:]  # 只显示最后3句
        for msg in msc_list:
            author = msg['author']
            text = msg['text']
            print(f"  {author}: {text}")
        
        notes = case['annotation'].get('notes', '')
        if notes:
            print(f"  标注备注: {notes}")


@click.command()
@click.option('--annotations-file', '-f', default='./label_tmp/empathy_annotations.jsonl', help='标注结果文件路径')
@click.option('--show-cases', is_flag=True, help='显示错误分类的具体案例')
@click.option('--max-cases', default=5, help='显示的最大案例数量')
def main(annotations_file, show_cases, max_cases):
    """分析共情分类的准确率"""
    
    print("🎯 共情分类准确率分析")
    print("="*60)
    
    # 进行准确率分析
    results = analyze_accuracy(annotations_file)
    
    # 如果需要显示具体案例
    if show_cases:
        show_error_cases(annotations_file, max_cases)
    
    # 生成分析总结
    print(f"\n📝 分析总结:")
    print(f"• 在 {results['total_samples']} 个已标注样本中，AI模型的总体准确率为 {results['accuracy']:.1%}")
    print(f"• '需要共情'类别: 精确率 {results['empathy_precision']:.1%}, 召回率 {results['empathy_recall']:.1%}")
    print(f"• '非共情场景'类别: 精确率 {results['no_empathy_precision']:.1%}, 召回率 {results['no_empathy_recall']:.1%}")
    print(f"• 宏平均F1分数: {results['macro_f1']:.3f}")


if __name__ == "__main__":
    main()