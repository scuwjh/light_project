#!/usr/bin/env python3
"""
共情分类器标注项目创建和数据导入工具
合并了项目创建和数据转换导入功能
"""
import os
import sys
import json
import time
import click
import shutil
import datetime
from collections import Counter
import random
import asyncio
import logging
import collections
import functools
import itertools
from functools import partial
import traceback
import requests
from tqdm import tqdm, trange

# 添加项目根目录到 Python 路径，以便导入 pytools 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool


# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'a7609b112daeebc7d7c1cb30c92e118d4853e9e8'


def create_empathy_clf_project():
    """创建共情分类标注项目"""
    
    # 标注配置 - 基于共情类型A/B/C/D分类
    label_config = '''
    <View>
      <Header value="共情句子分类标注任务" />
      <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
        <Text name="context_info" value="对话信息: $info" />
      </View>
      
      <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
      
      <View style="padding: 15px; background-color: #e8f4f8; border-radius: 8px; margin: 20px 0;">
        <Header value="需要分类的共情句子:" />
        <Text name="empathy_sentence" value="$empathy_sentence" />
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 20px 0;">
        <Header value="模型预测结果:" />
        <Text name="model_prediction" value="模型预测: $model_prediction" />
      </View>
      
      <View>
        <Header value="请判断这个句子的共情类型:" style="font-size: 18px; font-weight: bold; color: #333;" />
        <Choices name="empathy_type" toName="prg" required="true" choice="single" showInline="false">
          <Choice value="A" style="background-color: #FFE4E1; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="B" style="background-color: #E6E6FA; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="C" style="background-color: #F0FFF0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="D" style="background-color: #FFF8DC; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他(非共情)" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px; font-weight: bold;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #f0f8ff; border-radius: 8px; margin: 20px 0;">
        <Header value="标注说明:" />
        <Text name="instructions" value="请根据上下文判断这个句子的类型：
A类：情感共鸣 - 表达理解和共鸣，如'我理解你的感受'
B类：认知共鸣 - 表达认知上的理解，如'我知道这很难'
C类：积极鼓励 - 提供积极的支持和鼓励，如'你值得更好的'
D类：安慰抚慰 - 提供安慰和情感抚慰，如'别难过'
其他(非共情)：如果认为这个句子不属于以上任何共情类型，请选择此项" />
      </View>
      
      <TextArea name="notes" toName="prg" 
                placeholder="如果有任何备注或问题，请在这里记录..." 
                rows="3" 
                maxSubmissions="1" 
                showSubmitButton="false" />
    </View>
    '''
    
    project_data = {
        "title": "共情句子分类标注-模型结果检查(含非共情选项)",
        "description": "检查共情分类器模型预测的共情句子类型是否准确。需要标注员根据对话上下文判断句子的具体类型(A/B/C/D/其他(非共情))。现在包含非共情选项，可以纠正模型的误判。",
        "label_config": label_config,
        "is_public": True,
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": "#4CAF50"
    }
    
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )
    
    if response.status_code == 201:
        project_id = response.json()['id']
        print(f"项目创建成功！项目ID: {project_id}")
        return project_id
    else:
        print(f"项目创建失败: {response.status_code} - {response.text}")
        return None


def convert_empathy_clf_to_label_studio(data_path, max_size=None):
    """
    将共情分类器数据转换为Label Studio格式
    """
    print(f"开始处理数据: {data_path}")
    raw_data = tools.read_jsonl(data_path)[:max_size] if max_size else tools.read_jsonl(data_path)
    
    dialogue_input_list = []
    counter = Counter()
    
    empathy_type_counter = Counter()

    for item in tqdm(raw_data, desc="处理共情分类数据"):
        # 跳过没有结果的数据
        if not item.get('res') or not item.get('msc_dict'):
            counter['no_res_or_msc_dict'] += 1
            continue
            
        pair_id = item['pair_id']
        msg_idx = item['msg_idx']
        
        # 获取对话历史
        msc_dict = item['msc_dict']
        
        # 获取模型预测的共情句子
        empathy_results = [j for j in item['res'] if j.get('is_empathy') is True]
        
        if not empathy_results:
            counter['no_empathy_results'] += 1
            continue
            
        # 构建对话历史
        dialogue_history = []
        for i, msg in enumerate(msc_dict):
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', ''),
                "timestamp": msg.get('ts_ms', '')
            })
        
        # 为每个共情句子创建标注任务
        for empathy_result in empathy_results:
            sentence_idx = empathy_result.get('sentence_idx')
            empathy_type = empathy_result.get('empathy_type', 'unknown')
            
            if sentence_idx is None or sentence_idx > len(msc_dict):
                counter['invalid_sentence_idx'] += 1
                continue
                
            # 获取共情句子
            empathy_sentence = msc_dict[sentence_idx-1]['text'] if sentence_idx > 0 else ""
            
            if not empathy_sentence or msc_dict[sentence_idx-1].get('from_user', True):
                counter['invalid_sentence'] += 1
                continue
                
            # 构建上下文（包含共情句子之前的对话）
            context_dialogue = dialogue_history[:sentence_idx]
            
            # 构建数据项 - 将info转换为字符串格式
            info_str = f"对话ID: {pair_id} | 消息索引: {msg_idx} | 句子索引: {sentence_idx} | 模型预测: {empathy_type} | 共情句子: {empathy_sentence}"
            
            data_item = {
                'info': info_str,
                'msc_list': context_dialogue,
                'empathy_sentence': empathy_sentence,
                'model_prediction': empathy_type
            }
            if empathy_type_counter[empathy_type] > 100:
                continue
            empathy_type_counter[empathy_type] += 1
            
            # 创建预测结果
            prediction_result = [
                {
                    "value": {
                        "choices": [empathy_type]
                    },
                    "from_name": "empathy_type",
                    "to_name": "prg",
                    "type": "choices"
                }
            ]
            
            each_item = {
                "data": data_item,
                "predictions": [{
                    "model_version": "qwen3b_empathy_clf",
                    "result": prediction_result
                }]
            }
            
            dialogue_input_list.append(each_item)
            counter['valid_samples'] += 1

        if sum(empathy_type_counter.values()) >= 399:
            break
            
    print(f"数据处理完成:")
    for key, count in counter.items():
        print(f"  {key}: {count}")
        
    return dialogue_input_list


def import_tasks_to_project(project_id, data_path):
    """导入任务到项目"""
    
    # 读取数据
    tasks = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                tasks.append(json.loads(line.strip()))
    
    print(f"准备导入 {len(tasks)} 个任务到项目 {project_id}")
    
    # 批量导入任务
    batch_size = 50
    for i in tqdm(range(0, len(tasks), batch_size), desc="导入任务"):
        batch = tasks[i:i+batch_size]
        
        response = requests.post(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
            headers={'Authorization': f'Token {API_KEY}'},
            json=batch
        )
        
        if response.status_code != 201:
            print(f"导入失败: {response.status_code} - {response.text}")
            continue
    
    print(f"任务导入完成！")


def create_empathy_multi_sentence_project():
    """创建多句子共情分类标注项目"""
    
    # 标注配置 - 支持多句子标注（最多10个句子）
    label_config = '''
    <View>
      <Header value="多句子共情分类标注任务" />
      <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
        <Text name="context_info" value="对话信息: $info" />
      </View>
      
      <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
      
      <View style="padding: 15px; background-color: #e8f4f8; border-radius: 8px; margin: 20px 0;">
        <Header value="需要分类的句子列表:" />
        <Text name="sentences_info" value="共 $sentence_count 个句子需要标注" />
        <Text name="sentences_list" value="$sentences_display" />
      </View>
      
      <!-- 动态生成句子1-10 -->
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_0_text">
        <Header value="句子 1:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_0_text" value="$sentence_0_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_0_prediction" value="模型预测: $sentence_0_prediction" style="color: #666;" />
        <Choices name="empathy_type_0" toName="prg" required="true" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_1_text">
        <Header value="句子 2:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_1_text" value="$sentence_1_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_1_prediction" value="模型预测: $sentence_1_prediction" style="color: #666;" />
        <Choices name="empathy_type_1" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_2_text">
        <Header value="句子 3:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_2_text" value="$sentence_2_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_2_prediction" value="模型预测: $sentence_2_prediction" style="color: #666;" />
        <Choices name="empathy_type_2" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_3_text">
        <Header value="句子 4:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_3_text" value="$sentence_3_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_3_prediction" value="模型预测: $sentence_3_prediction" style="color: #666;" />
        <Choices name="empathy_type_3" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_4_text">
        <Header value="句子 5:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_4_text" value="$sentence_4_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_4_prediction" value="模型预测: $sentence_4_prediction" style="color: #666;" />
        <Choices name="empathy_type_4" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_5_text">
        <Header value="句子 6:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_5_text" value="$sentence_5_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_5_prediction" value="模型预测: $sentence_5_prediction" style="color: #666;" />
        <Choices name="empathy_type_5" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_6_text">
        <Header value="句子 7:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_6_text" value="$sentence_6_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_6_prediction" value="模型预测: $sentence_6_prediction" style="color: #666;" />
        <Choices name="empathy_type_6" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_7_text">
        <Header value="句子 8:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_7_text" value="$sentence_7_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_7_prediction" value="模型预测: $sentence_7_prediction" style="color: #666;" />
        <Choices name="empathy_type_7" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_8_text">
        <Header value="句子 9:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_8_text" value="$sentence_8_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_8_prediction" value="模型预测: $sentence_8_prediction" style="color: #666;" />
        <Choices name="empathy_type_8" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 15px 0; border: 2px solid #ddd;" visibleWhen="$sentence_9_text">
        <Header value="句子 10:" style="color: #333; font-weight: bold;" />
        <Text name="sentence_9_text" value="$sentence_9_text" style="font-size: 16px; margin: 10px 0;" />
        <Text name="sentence_9_prediction" value="模型预测: $sentence_9_prediction" style="color: #666;" />
        <Choices name="empathy_type_9" toName="prg" required="false" choice="single" showInline="false">
          <Choice value="完全共情" style="background-color: #E6F3FF; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="句子部分共情" style="background-color: #FFF2E6; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不包含共情成分" style="background-color: #F0F0F0; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="其他" style="background-color: #FFCCCC; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #f0f8ff; border-radius: 8px; margin: 20px 0;">
        <Header value="标注说明:" />
        <Text name="instructions" value="请根据上下文判断每个句子的类型：
完全共情：句子仅包含共情成分，如情感共鸣、认知理解、积极支持等
句子部分共情：句子混合了共情和非共情成分
不包含共情成分：句子完全不包含共情成分，如纯粹的建议、解读、预测等
其他：无法确定或特殊情况" />
      </View>
      
      <TextArea name="notes" toName="prg" 
                placeholder="如果有任何备注或问题，请在这里记录..." 
                rows="3" 
                maxSubmissions="1" 
                showSubmitButton="false" />
    </View>
    '''
    
    project_data = {
        "title": "多句子共情分类标注-三分类模型检查",
        "description": "检查三分类共情模型的预测结果。每个标注任务包含同一对话中的多个句子，需要标注员根据对话上下文判断每个句子的共情类型（完全共情/句子部分共情/不包含共情成分/其他）。",
        "label_config": label_config,
        "is_public": True,
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": "#FF9800"
    }
    
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )
    
    if response.status_code == 201:
        project_id = response.json()['id']
        print(f"多句子共情分类项目创建成功！项目ID: {project_id}")
        return project_id
    else:
        print(f"项目创建失败: {response.status_code} - {response.text}")
        return None


def convert_multi_sentence_empathy_to_label_studio(data_path, max_size=None):
    """
    将多句子共情分类数据转换为Label Studio格式
    按msg_id分组，实现选择性标注
    """
    print(f"开始处理多句子共情数据: {data_path}")
    raw_data = tools.read_jsonl(data_path)[:max_size] if max_size else tools.read_jsonl(data_path)
    
    # 按msg_id分组
    msg_groups = {}
    for item in raw_data:
        msg_id = item['msg_id']
        if msg_id not in msg_groups:
            msg_groups[msg_id] = []
        msg_groups[msg_id].append(item)
    
    print(f"共有 {len(msg_groups)} 个不同的msg_id，{len(raw_data)} 个句子")
    
    dialogue_input_list = []
    counter = Counter()
    empathy_type_counter = Counter()
    
    for msg_id, sentences in tqdm(msg_groups.items(), desc="处理msg_id组"):
        if not sentences:
            continue
        
        # 获取第一个句子的对话上下文（同一msg_id的句子共享相同的对话历史）
        msc_dict = sentences[0]['msc_dict']
        
        # 统计各类型句子数量
        empathy_sentences = []
        partial_empathy_sentences = []
        non_empathy_sentences = []
        
        for sentence in sentences:
            res = sentence.get('res', {})
            empathy_type = res.get('is_empathy', '')
            
            sentence_data = {
                'text': sentence['text'],
                'model_prediction': empathy_type,
                'idx': sentence.get('idx', 0)
            }
            
            if empathy_type == '完全共情':
                empathy_sentences.append(sentence_data)
            elif empathy_type == '句子部分共情':
                partial_empathy_sentences.append(sentence_data)
            elif empathy_type == '不包含共情成分':
                non_empathy_sentences.append(sentence_data)
        
        # 选择需要标注的句子
        selected_sentences = []
        
        # 1. 完全共情和部分共情句子都要标注
        selected_sentences.extend(empathy_sentences)
        selected_sentences.extend(partial_empathy_sentences)
        
        # 2. 不包含共情成分的句子选择30%
        if non_empathy_sentences:
            sample_size = max(1, int(len(non_empathy_sentences) * 0.3))
            selected_non_empathy = random.sample(non_empathy_sentences, sample_size)
            selected_sentences.extend(selected_non_empathy)
        
        # 如果没有选中的句子，跳过这个msg_id
        if not selected_sentences:
            counter['no_selected_sentences'] += 1
            continue
        
        # 按idx排序
        selected_sentences.sort(key=lambda x: x['idx'])
        
        # 构建对话历史
        dialogue_history = []
        for i, msg in enumerate(msc_dict):
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', ''),
                "timestamp": msg.get('ts_ms', '')
            })
        
        # 拆分句子为多个页面（每页最多10个句子）
        total_sentences = len(selected_sentences)
        sentences_per_page = 10
        num_pages = (total_sentences + sentences_per_page - 1) // sentences_per_page  # 向上取整
        
        for page_idx in range(num_pages):
            start_idx = page_idx * sentences_per_page
            end_idx = min(start_idx + sentences_per_page, total_sentences)
            page_sentences = selected_sentences[start_idx:end_idx]
            
            # 构建数据项
            if num_pages > 1:
                info_str = f"对话ID: {msg_id} (第{page_idx+1}/{num_pages}页) | 句子总数: {len(sentences)} | 当前页句子数: {len(page_sentences)} | 完全共情: {len(empathy_sentences)} | 部分共情: {len(partial_empathy_sentences)} | 非共情: {len(non_empathy_sentences)}"
            else:
                info_str = f"对话ID: {msg_id} | 句子总数: {len(sentences)} | 标注句子数: {len(page_sentences)} | 完全共情: {len(empathy_sentences)} | 部分共情: {len(partial_empathy_sentences)} | 非共情: {len(non_empathy_sentences)}"
            
            # 创建句子显示列表
            sentences_display = []
            for i, sentence in enumerate(page_sentences):
                global_idx = start_idx + i + 1
                sentences_display.append(f"{global_idx}. {sentence['text'][:100]}{'...' if len(sentence['text']) > 100 else ''}")
            
            data_item = {
                'info': info_str,
                'msc_list': dialogue_history,
                'sentence_count': len(page_sentences),
                'sentences_display': '\n'.join(sentences_display)
            }
            
            # 为每个句子创建单独的字段（最多10个）
            for i in range(10):
                if i < len(page_sentences):
                    sentence = page_sentences[i]
                    data_item[f'sentence_{i}_text'] = sentence['text']
                    data_item[f'sentence_{i}_prediction'] = sentence['model_prediction']
                else:
                    data_item[f'sentence_{i}_text'] = ''
                    data_item[f'sentence_{i}_prediction'] = ''
            
            # 创建预测结果（用于预标注）
            prediction_result = []
            for idx, sentence in enumerate(page_sentences):
                if idx >= 10:  # 只支持前10个句子
                    break
                    
                empathy_type = sentence['model_prediction']
                
                prediction_result.append({
                    "value": {
                        "choices": [empathy_type]
                    },
                    "from_name": f"empathy_type_{idx}",
                    "to_name": "prg",
                    "type": "choices"
                })
            
            each_item = {
                "data": data_item,
                "predictions": [{
                    "model_version": "qwq32b_3clf_empathy",
                    "result": prediction_result
                }]
            }
            
            dialogue_input_list.append(each_item)
            counter['valid_msg_groups'] += 1
            
            # 统计各类型数量
            for sentence in page_sentences:
                empathy_type_counter[sentence['model_prediction']] += 1
        
        # 限制处理数量
        if counter['valid_msg_groups'] >= 200:
            break
            
    print(f"多句子共情数据处理完成:")
    for key, count in counter.items():
        print(f"  {key}: {count}")
    
    print(f"选中句子类型分布:")
    for empathy_type, count in empathy_type_counter.items():
        print(f"  {empathy_type}: {count}")
        
    return dialogue_input_list


def create_empathy_ranking_project():
    """创建共情排序标注项目"""
    
    # 标注配置 - 基于共情排序和质量评估（简化版本）
    label_config = '''
    <View>
      <Header value="共情回复排序与质量评估标注任务" />
      <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
        <Text name="context_info" value="对话信息: $info" />
      </View>
      
      <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
      
      <View style="padding: 15px; background-color: #e8f4f8; border-radius: 8px; margin: 20px 0;">
        <Header value="当前排序的回复列表:" />
        <Text name="completion_list" value="$completion_list" />
      </View>
      
      <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 20px 0;">
        <Header value="模型预测结果:" />
        <Text name="model_prediction" value="模型排序: $model_prediction" />
      </View>
      
      <View>
        <Header value="1. 请判断每个回复的共情类型是否匹配:" style="font-size: 18px; font-weight: bold; color: #333;" />
        <Text name="empathy_matching_instructions" value="请为每个回复选择最匹配的共情类型:" />
        
        <!-- 简化版本：手动列出每个回复 -->
        <View style="padding: 15px; background-color: #f9f9f9; border-radius: 8px; margin: 15px 0; border: 1px solid #ddd;">
          <Header value="回复 1 (最高质量):" />
          <Text name="completion_0" value="$completions[0].text" />
          <Text name="model_type_0" value="模型预测类型: $completions[0].model_type" />
          
          <Choices name="empathy_type_0" toName="prg" required="true" choice="single" showInline="false">
            <Choice value="A" style="background-color: #FFE4E1; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="B" style="background-color: #E6E6FA; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="C" style="background-color: #F0FFF0; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="D" style="background-color: #FFF8DC; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="非共情" style="background-color: #FFCCCC; padding: 8px; margin: 3px; border-radius: 5px; font-weight: bold;"/>
          </Choices>
        </View>
        
        <View style="padding: 15px; background-color: #f9f9f9; border-radius: 8px; margin: 15px 0; border: 1px solid #ddd;">
          <Header value="回复 2:" />
          <Text name="completion_1" value="$completions[1].text" />
          <Text name="model_type_1" value="模型预测类型: $completions[1].model_type" />
          
          <Choices name="empathy_type_1" toName="prg" required="true" choice="single" showInline="false">
            <Choice value="A" style="background-color: #FFE4E1; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="B" style="background-color: #E6E6FA; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="C" style="background-color: #F0FFF0; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="D" style="background-color: #FFF8DC; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="非共情" style="background-color: #FFCCCC; padding: 8px; margin: 3px; border-radius: 5px; font-weight: bold;"/>
          </Choices>
        </View>
        
        <View style="padding: 15px; background-color: #f9f9f9; border-radius: 8px; margin: 15px 0; border: 1px solid #ddd;">
          <Header value="回复 3:" />
          <Text name="completion_2" value="$completions[2].text" />
          <Text name="model_type_2" value="模型预测类型: $completions[2].model_type" />
          
          <Choices name="empathy_type_2" toName="prg" required="true" choice="single" showInline="false">
            <Choice value="A" style="background-color: #FFE4E1; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="B" style="background-color: #E6E6FA; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="C" style="background-color: #F0FFF0; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="D" style="background-color: #FFF8DC; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="非共情" style="background-color: #FFCCCC; padding: 8px; margin: 3px; border-radius: 5px; font-weight: bold;"/>
          </Choices>
        </View>
        
        <View style="padding: 15px; background-color: #f9f9f9; border-radius: 8px; margin: 15px 0; border: 1px solid #ddd;">
          <Header value="回复 4:" />
          <Text name="completion_3" value="$completions[3].text" />
          <Text name="model_type_3" value="模型预测类型: $completions[3].model_type" />
          
          <Choices name="empathy_type_3" toName="prg" required="true" choice="single" showInline="false">
            <Choice value="A" style="background-color: #FFE4E1; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="B" style="background-color: #E6E6FA; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="C" style="background-color: #F0FFF0; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="D" style="background-color: #FFF8DC; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="非共情" style="background-color: #FFCCCC; padding: 8px; margin: 3px; border-radius: 5px; font-weight: bold;"/>
          </Choices>
        </View>
        
        <View style="padding: 15px; background-color: #f9f9f9; border-radius: 8px; margin: 15px 0; border: 1px solid #ddd;">
          <Header value="回复 5 (最低质量):" />
          <Text name="completion_4" value="$completions[4].text" />
          <Text name="model_type_4" value="模型预测类型: $completions[4].model_type" />
          
          <Choices name="empathy_type_4" toName="prg" required="true" choice="single" showInline="false">
            <Choice value="A" style="background-color: #FFE4E1; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="B" style="background-color: #E6E6FA; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="C" style="background-color: #F0FFF0; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="D" style="background-color: #FFF8DC; padding: 8px; margin: 3px; border-radius: 5px;"/>
            <Choice value="非共情" style="background-color: #FFCCCC; padding: 8px; margin: 3px; border-radius: 5px; font-weight: bold;"/>
          </Choices>
        </View>
        
      </View>
      
      <View style="padding: 15px; background-color: #f0f8ff; border-radius: 8px; margin: 20px 0;">
        <Header value="2. 请判断当前排序是否合理:" />
        <Text name="ranking_instructions" value="高质量共情回复应该排在前面，低质量共情排在后面。请评估当前排序的合理性。" />
        
        <Choices name="ranking_quality" toName="prg" required="true" choice="single" showInline="false">
          <Choice value="合理" style="background-color: #90EE90; padding: 10px; margin: 5px; border-radius: 5px;"/>
          <Choice value="不合理" style="background-color: #FFB6C1; padding: 10px; margin: 5px; border-radius: 5px;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #f0f8ff; border-radius: 8px; margin: 20px 0;">
        <Header value="标注说明:" />
        <Text name="instructions" value="共情类型说明：
A类：情感共鸣 - 表达理解和共鸣，如'我理解你的感受'
B类：认知共鸣 - 表达认知上的理解，如'我知道这很难'
C类：积极鼓励 - 提供积极的支持和鼓励，如'你值得更好的'
D类：安慰抚慰 - 提供安慰和情感抚慰，如'别难过'
非共情：不属于以上任何共情类型的回复" />
      </View>
      
      <TextArea name="notes" toName="prg" 
                placeholder="如果有任何备注或问题，请在这里记录..." 
                rows="3" 
                maxSubmissions="1" 
                showSubmitButton="false" />
    </View>
    '''
    
    project_data = {
        "title": "共情回复排序与质量评估标注",
        "description": "评估共情回复的排序质量和类型匹配准确性。需要标注员判断每个回复的共情类型是否正确，以及整体排序是否合理（高质量在前，低质量在后）。",
        "label_config": label_config,
        "is_public": True,
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": "#2196F3"
    }
    
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )
    
    if response.status_code == 201:
        project_id = response.json()['id']
        print(f"共情排序项目创建成功！项目ID: {project_id}")
        return project_id
    else:
        print(f"项目创建失败: {response.status_code} - {response.text}")
        return None


def extract_completions_from_prompt(prompt_text):
    """从包含多个completion标签的字符串中提取所有completion内容"""
    import re
    
    pattern = r'<completion idx=(\d+)>(.*?)</completion>'
    matches = re.findall(pattern, prompt_text, re.DOTALL)
    
    completions = []
    for idx, content in matches:
        cleaned_content = re.sub(r'\s+', ' ', content.strip())
        completions.append({
            'idx': int(idx),
            'text': cleaned_content
        })
    
    # 按idx排序
    completions.sort(key=lambda x: x['idx'])
    return completions


def convert_empathy_ranking_to_label_studio(data_path, max_size=None):
    """
    将共情排序数据转换为Label Studio格式
    """
    print(f"开始处理共情排序数据: {data_path}")
    raw_data = tools.read_jsonl(data_path)[:max_size] if max_size else tools.read_jsonl(data_path)
    
    dialogue_input_list = []
    counter = Counter()
    
    for item in tqdm(raw_data, desc="处理共情排序数据"):
        # 跳过没有结果的数据
        if not item.get('res') or not item.get('msc_dict'):
            counter['no_res_or_msc_dict'] += 1
            continue
            
        pair_id = item['pair_id']
        msg_idx = item['msg_idx']
        
        # 获取对话历史
        msc_dict = item['msc_dict']
        
        # 提取所有completion
        completions = extract_completions_from_prompt(item.get('prompt', ''))
        
        if not completions:
            counter['no_completions'] += 1
            continue
        
        # 检查是否所有结果都是非共情，如果是则跳过
        empathy_results = [r for r in item['res'] if r.get('is_empathy') is True]
        if not empathy_results:
            counter['all_non_empathy'] += 1
            continue
            
        # 构建模型预测结果映射（按原始completion索引）
        model_predictions = {}
        for result in item['res']:
            if 'completion_idx' in result:
                model_predictions[result['completion_idx']] = {
                    'is_empathy': result.get('is_empathy', False),
                    'empathy_type': result.get('empathy_type', 'unknown'),
                    'rank_position': None  # 将在后面设置
                }
        
        # 构建模型的真实排序（基于res数组的顺序）
        model_ranking_order = []
        for rank_position, result in enumerate(item['res'], 1):
            completion_idx = result.get('completion_idx')
            if completion_idx is not None and completion_idx in model_predictions:
                model_predictions[completion_idx]['rank_position'] = rank_position
                empathy_type = result.get('empathy_type', '非共情')
                if not result.get('is_empathy'):
                    empathy_type = '非共情'
                model_ranking_order.append(f"{completion_idx + 1}({empathy_type})")
        
        # 构建对话历史（限制最近15条消息，避免过长）
        dialogue_history = []
        recent_msgs = msc_dict[-15:] if len(msc_dict) > 15 else msc_dict
        for i, msg in enumerate(recent_msgs):
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            # 限制文本长度
            text = msg.get('text', '')
            if len(text) > 150:
                text = text[:150] + "..."
                
            dialogue_history.append({
                "author": author,
                "text": text,
                "timestamp": msg.get('ts_ms', '')
            })
        
        # 构建completion列表（按模型排序顺序，高质量在前）
        completion_list = []
        completions_with_model = []
        
        # 按模型排序顺序处理（res数组的顺序就是排名顺序）
        for rank_position, result in enumerate(item['res'], 1):
            completion_idx = result.get('completion_idx')
            if completion_idx is not None and completion_idx < len(completions):
                completion = completions[completion_idx]
                empathy_type = result.get('empathy_type', '非共情')
                if not result.get('is_empathy'):
                    empathy_type = '非共情'
                
                completion_list.append(f"{rank_position}. completion_{completion_idx + 1}: {completion['text'][:80]}")
                
                completions_with_model.append({
                    'text': completion['text'],
                    'model_type': empathy_type,
                    'completion_idx': completion_idx
                })
        
        # 构建数据项
        info_str = f"对话ID: {pair_id} | 消息索引: {msg_idx} | 回复数量: {len(completions)} | 共情回复: {len(empathy_results)}"
        
        data_item = {
            'info': info_str,
            'msc_list': dialogue_history,
            'completion_list': '\n'.join(completion_list),
            'model_prediction': ' -> '.join(model_ranking_order),
            'completions': completions_with_model
        }
        
        # 创建预测结果（用于预标注）
        prediction_result = []
        for idx, completion_with_model in enumerate(completions_with_model):
            empathy_type = completion_with_model['model_type']
            
            prediction_result.append({
                "value": {
                    "choices": [empathy_type]
                },
                "from_name": f"empathy_type_{idx}",
                "to_name": "prg",
                "type": "choices"
            })
        
        each_item = {
            "data": data_item,
            "predictions": [{
                "model_version": "qwen3b_empathy_ranking",
                "result": prediction_result
            }]
        }
        
        dialogue_input_list.append(each_item)
        counter['valid_samples'] += 1
        
        # 限制处理数量（导入约100条有效数据）
        if counter['valid_samples'] >= 100:
            break
            
    print(f"共情排序数据处理完成:")
    for key, count in counter.items():
        print(f"  {key}: {count}")
        
    return dialogue_input_list


@script.command()
@click.option('--data-path', '-d', required=True, help='输入数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/empathy_clf_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, help='最大处理数据量')
def convert(data_path, output_path, max_size):
    """转换共情分类数据为Label Studio格式"""
    
    print(f"开始转换数据: {data_path}")
    
    # 转换数据
    label_studio_data = convert_empathy_clf_to_label_studio(data_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"Label Studio格式数据已保存到: {output_path}")
    print(f"共生成 {len(label_studio_data)} 个标注任务")


@script.command()
@click.option('--data-path', '-d', help='要导入的数据文件路径（如果不提供则只创建项目）')
def create(data_path):
    """创建Label Studio项目并可选导入数据"""
    
    # 创建项目
    project_id = create_empathy_clf_project()
    
    if project_id and data_path:
        # 导入数据
        import_tasks_to_project(project_id, data_path)
        
        print(f"\n项目创建和数据导入完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {data_path}")
    elif project_id:
        print(f"\n项目创建完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")


@script.command()
@click.option('--data-path', '-d', required=True, help='共情排序数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/empathy_ranking_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, help='最大处理数据量')
def convert_ranking(data_path, output_path, max_size):
    """转换共情排序数据为Label Studio格式"""
    
    print(f"开始转换共情排序数据: {data_path}")
    
    # 转换数据
    label_studio_data = convert_empathy_ranking_to_label_studio(data_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"Label Studio格式数据已保存到: {output_path}")
    print(f"共生成 {len(label_studio_data)} 个标注任务")


@script.command()
@click.option('--data-path', '-d', help='要导入的排序数据文件路径（如果不提供则只创建项目）')
def create_ranking(data_path):
    """创建共情排序Label Studio项目并可选导入数据"""
    
    # 创建项目
    project_id = create_empathy_ranking_project()
    
    if project_id and data_path:
        # 导入数据
        import_tasks_to_project(project_id, data_path)
        
        print(f"\n项目创建和数据导入完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {data_path}")
    elif project_id:
        print(f"\n项目创建完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")


@script.command()
@click.option('--input-path', '-i', default='/data/shi/gen/empathy_completion_rank.jsonl.0916.done', help='输入排序数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/empathy_ranking_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, default=200, help='最大处理数据量')
def full_ranking_pipeline(input_path, output_path, max_size):
    """完整流程：转换共情排序数据并创建项目"""
    
    print("开始执行共情排序完整流程...")
    
    # 1. 转换数据
    print("步骤1: 转换共情排序数据格式")
    label_studio_data = convert_empathy_ranking_to_label_studio(input_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"数据转换完成，共生成 {len(label_studio_data)} 个标注任务")
    
    # 2. 创建项目并导入数据
    print("步骤2: 创建共情排序Label Studio项目")
    project_id = create_empathy_ranking_project()
    
    if project_id:
        print("步骤3: 导入排序数据到项目")
        import_tasks_to_project(project_id, output_path)
        
        print(f"\n共情排序完整流程完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {output_path}")


@script.command()
@click.option('--data-path', '-d', required=True, help='多句子共情数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/multi_sentence_empathy_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, help='最大处理数据量')
def convert_multi_sentence(data_path, output_path, max_size):
    """转换多句子共情数据为Label Studio格式"""
    
    print(f"开始转换多句子共情数据: {data_path}")
    
    # 转换数据
    label_studio_data = convert_multi_sentence_empathy_to_label_studio(data_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"Label Studio格式数据已保存到: {output_path}")
    print(f"共生成 {len(label_studio_data)} 个标注任务")


@script.command()
@click.option('--data-path', '-d', help='要导入的多句子数据文件路径（如果不提供则只创建项目）')
def create_multi_sentence(data_path):
    """创建多句子共情Label Studio项目并可选导入数据"""
    
    # 创建项目
    project_id = create_empathy_multi_sentence_project()
    
    if project_id and data_path:
        # 导入数据
        import_tasks_to_project(project_id, data_path)
        
        print(f"\n项目创建和数据导入完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {data_path}")
    elif project_id:
        print(f"\n项目创建完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")


@script.command()
@click.option('--input-path', '-i', default='/data/shi/gen/empathy/judge_empathy_sentence.from_dialog_benchmark.3clf.jsonl.done.qwq-32b', help='输入多句子数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/multi_sentence_empathy_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, default=300, help='最大处理数据量')
def full_multi_sentence_pipeline(input_path, output_path, max_size):
    """完整流程：转换多句子共情数据并创建项目"""
    
    print("开始执行多句子共情完整流程...")
    
    # 1. 转换数据
    print("步骤1: 转换多句子共情数据格式")
    label_studio_data = convert_multi_sentence_empathy_to_label_studio(input_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"数据转换完成，共生成 {len(label_studio_data)} 个标注任务")
    
    # 2. 创建项目并导入数据
    print("步骤2: 创建多句子共情Label Studio项目")
    project_id = create_empathy_multi_sentence_project()
    
    if project_id:
        print("步骤3: 导入多句子数据到项目")
        import_tasks_to_project(project_id, output_path)
        
        print(f"\n多句子共情完整流程完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {output_path}")


@script.command()
@click.option('--input-path', '-i', default='/data/shi/gen/find_empathy_sentence.jsonl.0916.done', help='输入数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/empathy_clf_for_label_studio.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, default=10000, help='最大处理数据量')
def full_pipeline(input_path, output_path, max_size):
    """完整流程：转换共情分类数据并创建项目"""
    
    print("开始执行共情分类完整流程...")
    
    # 1. 转换数据
    print("步骤1: 转换共情分类数据格式")
    label_studio_data = convert_empathy_clf_to_label_studio(input_path, max_size=max_size)
    
    # 保存数据为JSONL格式
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in label_studio_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"数据转换完成，共生成 {len(label_studio_data)} 个标注任务")
    
    # 2. 创建项目并导入数据
    print("步骤2: 创建共情分类Label Studio项目")
    project_id = create_empathy_clf_project()
    
    if project_id:
        print("步骤3: 导入分类数据到项目")
        import_tasks_to_project(project_id, output_path)
        
        print(f"\n共情分类完整流程完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"数据文件: {output_path}")


def export_multi_sentence_annotations(project_id, output_path=None):
    """导出多句子共情分类项目的标注结果"""
    
    # 使用分页方式获取项目中的所有任务
    all_tasks = []
    page = 1
    page_size = 100
    
    while True:
        api_params = {
            'project': project_id,
            'page': page,
            'page_size': page_size,
            'fields': 'all',
        }
        
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params=api_params
        )
        
        if response.status_code != 200:
            print(f"获取项目任务失败: {response.status_code} - {response.text}")
            return None
        
        result = response.json()
        
        # 处理不同的响应格式
        if isinstance(result, dict):
            tasks = result.get('tasks', [])
            count = result.get('total', 0)
        else:
            tasks = result
            count = len(tasks)
        
        if not tasks:
            break
            
        all_tasks.extend(tasks)
        
        # 如果返回的任务数少于page_size，说明已经获取完所有任务
        if len(tasks) < page_size:
            break
            
        page += 1
        
        # 防止无限循环，最多获取100页
        if page > 100:
            print("警告：达到最大页数限制，可能还有未获取的任务")
            break
    
    tasks = all_tasks
    print(f"项目 {project_id} 共有 {len(tasks)} 个任务")
    
    # 统计信息
    total_tasks = len(tasks)
    annotated_tasks = 0
    total_sentences = 0
    annotated_sentences = 0
    
    # 按msg_id分组统计
    msg_groups = {}
    sentence_type_stats = Counter()
    prediction_vs_annotation = Counter()
    
    # 准确率统计
    total_matches = 0
    total_mismatches = 0
    type_accuracy_stats = {}  # {类型: {'correct': count, 'total': count}}
    
    export_data = []
    
    for task in tasks:
        task_id = task['id']
        task_data = task.get('data', {})
        info = task_data.get('info', '')
        
        # 从info中提取msg_id和页数信息
        import re
        msg_id_match = re.search(r'对话ID: (\d+)', info)
        page_match = re.search(r'第(\d+)/(\d+)页', info)
        
        if not msg_id_match:
            continue
            
        msg_id = int(msg_id_match.group(1))
        page_num = int(page_match.group(1)) if page_match else 1
        total_pages = int(page_match.group(2)) if page_match else 1
        
        # 初始化msg_id组
        if msg_id not in msg_groups:
            # 转换msc_list格式为正确的msc_dict格式
            msc_list = task_data.get('msc_list', [])
            msc_dict = []
            for msg in msc_list:
                msc_dict.append({
                    'from_user': True if msg.get('author', '') == "User" else False,
                    'text': msg.get('text', ''),
                    'ts_ms': msg.get('timestamp', 0)
                })
            
            msg_groups[msg_id] = {
                'total_pages': total_pages,
                'pages': {},
                'msc_dict': msc_dict,
                'sentences': [],
                'annotations': []
            }
        
        # 获取标注结果
        annotations = task.get('annotations', [])
        predictions = task.get('predictions', [])
        
        if annotations:
            annotated_tasks += 1
            
            for annotation in annotations:
                annotation_results = annotation.get('result', [])
                prediction_results = predictions[0].get('result', []) if predictions else []
                
                # 提取当前页的句子和标注
                page_sentences = []
                page_annotations = []
                
                # 处理每个句子（最多10个）
                for i in range(10):
                    sentence_text = task_data.get(f'sentence_{i}_text', '')
                    sentence_prediction = task_data.get(f'sentence_{i}_prediction', '')
                    
                    if not sentence_text:
                        break
                    
                    total_sentences += 1
                    
                    # 查找对应的标注结果
                    annotation_type = None
                    prediction_type = sentence_prediction
                    
                    for result in annotation_results:
                        if result.get('from_name') == f'empathy_type_{i}':
                            choices = result.get('value', {}).get('choices', [])
                            if choices:
                                annotation_type = choices[0]
                                annotated_sentences += 1
                                break
                    
                    if annotation_type:
                        # 统计标注类型
                        sentence_type_stats[annotation_type] += 1
                        
                        # 准确率统计
                        is_match = annotation_type == prediction_type
                        if is_match:
                            total_matches += 1
                        else:
                            total_mismatches += 1
                            mismatch_key = f"{prediction_type} -> {annotation_type}"
                            prediction_vs_annotation[mismatch_key] += 1
                        
                        # 按类型统计准确率
                        if annotation_type not in type_accuracy_stats:
                            type_accuracy_stats[annotation_type] = {'correct': 0, 'total': 0}
                        if prediction_type not in type_accuracy_stats:
                            type_accuracy_stats[prediction_type] = {'correct': 0, 'total': 0}
                        
                        # 更新人工标注类型的统计
                        type_accuracy_stats[prediction_type]['total'] += 1
                        if is_match:
                            type_accuracy_stats[prediction_type]['correct'] += 1
                    
                    sentence_data = {
                        'text': sentence_text,
                        'model_prediction': prediction_type,
                        'human_annotation': annotation_type,
                        'is_mismatch': annotation_type != prediction_type if annotation_type else False,
                        'sentence_idx': i,
                        'page_num': page_num,
                        'global_idx': (page_num - 1) * 10 + i + 1
                    }
                    
                    page_sentences.append(sentence_data)
                    page_annotations.append(annotation_type)
                
                # 将页面数据添加到msg_id组
                msg_groups[msg_id]['pages'][page_num] = {
                    'sentences': page_sentences,
                    'annotations': page_annotations
                }
    
    # 合并同一个msg_id的多页数据
    for msg_id, group_data in msg_groups.items():
        all_sentences = []
        all_annotations = []
        
        # 按页数顺序合并
        for page_num in sorted(group_data['pages'].keys()):
            page_data = group_data['pages'][page_num]
            all_sentences.extend(page_data['sentences'])
            all_annotations.extend(page_data['annotations'])
        
        if all_sentences:  # 只导出有句子的数据
            export_item = {
                'msg_id': msg_id,
                'msc_dict': group_data['msc_dict'],
                'total_pages': group_data['total_pages'],
                'total_sentences': len(all_sentences),
                'annotated_sentences': len([a for a in all_annotations if a]),
                'sentences': all_sentences
            }
            export_data.append(export_item)
    
    # 输出统计信息
    print(f"\n多句子标注统计:")
    print(f"  总任务数: {total_tasks}")
    print(f"  已标注任务数: {annotated_tasks}")
    print(f"  总句子数: {total_sentences}")
    print(f"  已标注句子数: {annotated_sentences}")
    print(f"  msg_id组数: {len(msg_groups)}")
    print(f"  有效导出组数: {len(export_data)}")
    
    if total_tasks > 0:
        print(f"  任务标注完成率: {annotated_tasks/total_tasks*100:.1f}%")
    if total_sentences > 0:
        print(f"  句子标注完成率: {annotated_sentences/total_sentences*100:.1f}%")
    
    # 输出句子类型分布
    print(f"\n句子类型分布:")
    for sentence_type, count in sentence_type_stats.most_common():
        percentage = count / annotated_sentences * 100 if annotated_sentences > 0 else 0
        print(f"  {sentence_type}: {count} ({percentage:.1f}%)")
    
    # 输出准确率统计
    print(f"\n📊 准确率统计:")
    if annotated_sentences > 0:
        overall_accuracy = total_matches / annotated_sentences * 100
        print(f"  总体准确率: {total_matches}/{annotated_sentences} ({overall_accuracy:.1f}%)")
        print(f"  正确预测: {total_matches}")
        print(f"  错误预测: {total_mismatches}")
    
    # 按类型的准确率
    if type_accuracy_stats:
        print(f"\n各类型准确率:")
        for type_name in sorted(type_accuracy_stats.keys()):
            stats = type_accuracy_stats[type_name]
            if stats['total'] > 0:
                accuracy = stats['correct'] / stats['total'] * 100
                print(f"  {type_name}: {stats['correct']}/{stats['total']} ({accuracy:.1f}%)")
    
    # 输出不匹配详情
    if prediction_vs_annotation:
        print(f"\n预测与标注不匹配详情:")
        total_mismatches_detail = sum(prediction_vs_annotation.values())
        for mismatch_key, count in prediction_vs_annotation.most_common():
            percentage = count / total_mismatches_detail * 100 if total_mismatches_detail > 0 else 0
            print(f"  {mismatch_key}: {count} ({percentage:.1f}%)")
    
    # 保存结果
    if output_path:
        # 计算准确率统计摘要
        accuracy_summary = {
            'overall_accuracy': total_matches / annotated_sentences * 100 if annotated_sentences > 0 else 0,
            'total_matches': total_matches,
            'total_mismatches': total_mismatches,
            'annotated_sentences': annotated_sentences,
            'type_accuracy': {}
        }
        
        for type_name, stats in type_accuracy_stats.items():
            if stats['total'] > 0:
                accuracy_summary['type_accuracy'][type_name] = {
                    'correct': stats['correct'],
                    'total': stats['total'],
                    'accuracy': stats['correct'] / stats['total'] * 100
                }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            # 首先写入准确率摘要
            summary_item = {
                'type': 'accuracy_summary',
                'summary': accuracy_summary,
                'prediction_vs_annotation': dict(prediction_vs_annotation),
                'sentence_type_distribution': dict(sentence_type_stats)
            }
            f.write(json.dumps(summary_item, ensure_ascii=False) + '\n')
            
            # 然后写入实际数据
            for item in export_data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
        print(f"\n标注结果已导出到: {output_path}")
        print(f"💾 导出文件包含准确率摘要和 {len(export_data)} 个msg_id组的详细数据")
    
    return export_data


def export_project_annotations(project_id, output_path=None):
    """导出项目的标注结果"""
    
    # 使用分页方式获取项目中的所有任务
    all_tasks = []
    page = 1
    page_size = 100  # 每页获取100个任务
    
    while True:
        api_params = {
            'project': project_id,
            'page': page,
            'page_size': page_size,
            'fields': 'all',
        }
        
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params=api_params
        )
        
        if response.status_code != 200:
            print(f"获取项目任务失败: {response.status_code} - {response.text}")
            return None
        
        result = response.json()
        
        # 处理不同的响应格式
        if isinstance(result, dict):
            tasks = result.get('tasks', [])
            count = result.get('total', 0)
        else:
            tasks = result
            count = len(tasks)
        
        if not tasks:
            break
            
        all_tasks.extend(tasks)
        
        # 如果返回的任务数少于page_size，说明已经获取完所有任务
        if len(tasks) < page_size:
            break
            
        page += 1
        
        # 防止无限循环，最多获取100页
        if page > 100:
            print("警告：达到最大页数限制，可能还有未获取的任务")
            break
    
    tasks = all_tasks
    print(f"项目 {project_id} 共有 {len(tasks)} 个任务")
    
    # 统计信息
    total_tasks = len(tasks)
    annotated_tasks = 0
    total_annotations = 0
    mismatch_count = 0
    empathy_type_error_count = 0
    
    # 共情类型统计
    empathy_type_stats = Counter()
    prediction_vs_annotation = Counter()
    
    export_data = []
    
    for task in tasks:
        task_id = task['id']
        task_data = task.get('data', {})
        
        # 获取标注结果
        annotations = task.get('annotations', [])
        
        if annotations:
            annotated_tasks += 1
            
            for annotation in annotations:
                total_annotations += 1
                
                # 获取预测结果（用于对比）
                predictions = task.get('predictions', [])
                
                # 提取标注的共情类型
                annotation_empathy_types = []
                annotation_results = annotation.get('result', [])
                
                for result in annotation_results:
                    if result.get('from_name') == 'empathy_type' and result.get('type') == 'choices':
                        choices = result.get('value', {}).get('choices', [])
                        annotation_empathy_types.extend(choices)
                
                # 提取预测的共情类型
                prediction_empathy_types = []
                if predictions:
                    prediction_results = predictions[0].get('result', [])
                    for result in prediction_results:
                        if result.get('from_name') == 'empathy_type' and result.get('type') == 'choices':
                            choices = result.get('value', {}).get('choices', [])
                            prediction_empathy_types.extend(choices)
                
                # 统计共情类型
                for empathy_type in annotation_empathy_types:
                    empathy_type_stats[empathy_type] += 1
                
                # 检查是否不匹配
                has_mismatch = False
                if annotation_empathy_types and prediction_empathy_types:
                    # 比较标注和预测的共情类型
                    if set(annotation_empathy_types) != set(prediction_empathy_types):
                        has_mismatch = True
                        mismatch_count += 1
                        
                        # 记录不匹配的具体情况
                        annotation_key = ','.join(sorted(annotation_empathy_types))
                        prediction_key = ','.join(sorted(prediction_empathy_types))
                        mismatch_key = f"{prediction_key} -> {annotation_key}"
                        prediction_vs_annotation[mismatch_key] += 1

                    if '其他(非共情)' in str(annotation_empathy_types):
                        empathy_type_error_count += 1  # 统计被标注为非共情的数量
                
                # 转换dialogue格式为msc_dict
                msc_list = task_data.get('msc_list', [])
                msc_dict = []
                for msg in msc_list:
                    msc_dict.append({
                        'from_user': True if msg.get('author', '') == "User" else False,
                        'text': msg.get('text', ''),
                        'ts_ms': msg.get('timestamp', 0)
                    })
                
                # 构建简化的标注结果 - 只保留核心信息，使用英文key
                annotation_result = {
                    'msc_dict': msc_dict,
                    'empathy_sentence': task_data.get('empathy_sentence', ''),
                    'model_prediction': task_data.get('model_prediction', ''),
                    'human_annotation': annotation_empathy_types[0] if annotation_empathy_types else '',
                    'is_mismatch': has_mismatch
                }
                
                export_data.append(annotation_result)
    
    # 输出统计信息
    print(f"\n标注统计:")
    print(f"  总任务数: {total_tasks}")
    print(f"  已标注任务数: {annotated_tasks}")
    print(f"  总标注结果数: {total_annotations}")
    print(f"  预测与标注不匹配数: {mismatch_count}")
    print(f"  其他(非共情)标注错误数: {empathy_type_error_count}")
    if total_tasks > 0:
        print(f"  标注完成率: {annotated_tasks/total_tasks*100:.1f}%")
    else:
        print(f"  标注完成率: 0.0%")
    if total_annotations > 0:
        print(f"  不匹配率: {mismatch_count/total_annotations*100:.1f}%")
    else:
        print(f"  不匹配率: 0.0%")
    
    # 输出共情类型分布
    print(f"\n共情类型分布:")
    for empathy_type, count in empathy_type_stats.most_common():
        percentage = count / total_annotations * 100 if total_annotations > 0 else 0
        print(f"  {empathy_type}: {count} ({percentage:.1f}%)")
    
    # 输出不匹配详情
    if prediction_vs_annotation:
        print(f"\n预测与标注不匹配详情:")
        for mismatch_key, count in prediction_vs_annotation.most_common():
            print(f"  {mismatch_key}: {count}")
    
    # 保存结果
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in export_data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
        print(f"\n标注结果已导出到: {output_path}")
    
    return export_data


@script.command()
@click.option('--project-id', '-p', default=370, help='多句子共情Label Studio项目ID (默认: 370)')
@click.option('--output-path', '-o', default='/data/shi/gen/multi_sentence_empathy_annotations.jsonl', help='输出文件路径 (默认: /data/shi/gen/multi_sentence_empathy_annotations.jsonl)')
def export_multi_sentence(project_id, output_path):
    """导出多句子共情分类项目的标注结果"""
    
    print(f"开始导出多句子共情项目 {project_id} 的标注结果...")
    
    # 导出标注结果
    export_data = export_multi_sentence_annotations(project_id, output_path)
    
    if export_data:
        print(f"\n导出完成！共导出 {len(export_data)} 个msg_id组的标注结果")
    else:
        print("导出失败！")


@script.command()
@click.option('--project-id', '-p', default=353, help='Label Studio项目ID (默认: 353)')
@click.option('--output-path', '-o', help='输出文件路径 (可选)')
def export_annotations(project_id, output_path):
    """导出共情分类项目的标注结果"""
    
    print(f"开始导出项目 {project_id} 的标注结果...")
    
    # 导出标注结果
    export_data = export_project_annotations(project_id, output_path)
    
    if export_data:
        print(f"\n导出完成！共导出 {len(export_data)} 条标注结果")
    else:
        print("导出失败！")


@script.command()
@click.option('--project-id', '-p', required=True, help='共情优先级Label Studio项目ID')
@click.option('--output-path', '-o', help='输出文件路径 (可选，默认为 empathy_priority_annotations_{project_id}.jsonl)')
def export_empathy_priority(project_id, output_path):
    """导出共情优先级标注项目的标注结果"""
    
    if not output_path:
        output_path = f'/data/shi/gen/empathy_priority_annotations_{project_id}.jsonl'
    
    print(f"开始导出共情优先级项目 {project_id} 的标注结果...")
    
    # 导出标注结果
    export_data = export_empathy_priority_annotations(project_id, output_path)
    
    if export_data:
        print(f"\n导出完成！共导出 {len(export_data)} 条标注结果")
    else:
        print("导出失败！")


@script.command()
def test():
    """测试命令行接口是否正常工作"""
    print("测试：命令行接口正常工作！")
    print("可用命令:")
    print("  convert              - 转换共情分类数据格式")
    print("  create               - 创建共情分类项目")  
    print("  full-pipeline        - 共情分类完整流程")
    print("  convert-ranking      - 转换共情排序数据格式")
    print("  create-ranking       - 创建共情排序项目")
    print("  full-ranking-pipeline - 共情排序完整流程")
    print("  convert-multi-sentence - 转换多句子共情数据格式")
    print("  create-multi-sentence  - 创建多句子共情项目")
    print("  full-multi-sentence-pipeline - 多句子共情完整流程")
    print("  export-multi-sentence - 导出多句子共情标注结果")
    print("  export-annotations   - 导出单句子共情标注结果")
    print("  export-empathy-priority - 导出共情优先级标注结果")
    print("  list-projects        - 列出所有项目")
    print("  test                 - 测试接口")
    print("\n示例用法:")
    print("  python empathy_label_studio.py convert -d input.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py create -d data.jsonl")
    print("  python empathy_label_studio.py full-pipeline -i input.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py convert-ranking -d ranking_data.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py create-ranking -d ranking_data.jsonl")
    print("  python empathy_label_studio.py full-ranking-pipeline -i ranking_data.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py convert-multi-sentence -d multi_data.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py create-multi-sentence -d multi_data.jsonl")
    print("  python empathy_label_studio.py full-multi-sentence-pipeline -i multi_data.jsonl -o output.jsonl")
    print("  python empathy_label_studio.py export-multi-sentence -p 370 -o annotations.jsonl")
    print("  python empathy_label_studio.py export-annotations -p 353 -o annotations.jsonl")
    print("  python empathy_label_studio.py export-empathy-priority -p 400 -o priority_annotations.jsonl")
    print("  python empathy_label_studio.py list-projects")
    print("  python empathy_label_studio.py test")


@script.command()
@click.option('--limit', '-l', type=int, default=20, help='显示项目数量限制')
def list_projects(limit):
    """列出所有Label Studio项目"""
    
    print("获取Label Studio项目列表...")
    
    response = requests.get(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'}
    )
    
    if response.status_code != 200:
        print(f"获取项目列表失败: {response.status_code} - {response.text}")
        return
    
    projects = response.json()
    print(f"\n找到 {len(projects)} 个项目:")
    print("-" * 80)
    
    # 处理不同的响应格式
    if isinstance(projects, dict):
        # 如果响应是字典格式，获取项目列表
        projects = projects.get('results', projects)
    
    for i, project in enumerate(projects[:limit]):
        project_id = project['id']
        title = project.get('title', '无标题')
        description = project.get('description', '无描述')
        task_count = project.get('task_number', 0)
        annotation_count = project.get('annotation_number', 0)
        created_at = project.get('created_at', '')
        
        print(f"项目ID: {project_id}")
        print(f"标题: {title}")
        print(f"描述: {description}")
        print(f"任务数: {task_count}")
        print(f"标注数: {annotation_count}")
        print(f"创建时间: {created_at}")
        print(f"URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print("-" * 80)


def create_empathy_priority_project():
    """创建共情优先级标注项目 - 四选一标注"""
    
    # 标注配置 - 基于共情优先级分类
    label_config = '''
    <View>
      <Header value="共情优先级标注任务" />
      <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
        <Text name="context_info" value="对话信息: $info" />
      </View>
      
      <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
      
      <View style="text-align: center;">
        <Header value="请判断这个对话上下文的共情需求类型:" style="font-size: 18px; font-weight: bold; color: #333; margin-bottom: 20px;" />
        <Choices name="empathy_category" toName="prg" required="true" choice="single" showInline="false">
          <Choice value="需要共情" style="background: linear-gradient(135deg, #FFB6C1, #FF91A4); padding: 20px 40px; margin: 10px auto; border-radius: 12px; font-weight: bold; border: 3px solid #FF69B4; display: block; text-align: center; width: 300px; font-size: 16px; color: #8B0000; box-shadow: 0 4px 12px rgba(255, 105, 180, 0.3); transition: all 0.3s ease;"/>
          <Choice value="连续共情" style="background: linear-gradient(135deg, #DDA0DD, #BA55D3); padding: 18px 30px; margin: 15px 10px; border-radius: 12px; font-weight: bold; border: 3px solid #9370DB; display: inline-block; text-align: center; width: 180px; font-size: 14px; color: #4B0082; box-shadow: 0 4px 10px rgba(147, 112, 219, 0.3); transition: all 0.3s ease;"/>
          <Choice value="用户情绪中性" style="background: linear-gradient(135deg, #98FB98, #90EE90); padding: 18px 30px; margin: 15px 10px; border-radius: 12px; font-weight: bold; border: 3px solid #32CD32; display: inline-block; text-align: center; width: 180px; font-size: 14px; color: #006400; box-shadow: 0 4px 10px rgba(50, 205, 50, 0.3); transition: all 0.3s ease;"/>
        </Choices>
      </View>
      
      <View style="padding: 15px; background-color: #f0f8ff; border-radius: 8px; margin: 20px 0;">
        <Header value="标注说明:" />
        <Text name="instructions" value="请根据对话上下文判断共情需求类型：
• 需要共情：用户表达了情感需求、负面情绪、困扰或需要情感支持
• 连续共情：顾问已经在连续提供共情，此时不需要额外共情
• 用户情绪中性：纯事实性咨询、信息查询，用户情绪平稳无明显情感需求" />
      </View>
      
      <TextArea name="notes" toName="prg" 
                placeholder="如果有任何备注或问题，请在这里记录..." 
                rows="3" 
                maxSubmissions="1" 
                showSubmitButton="false" />
    </View>
    '''
    
    project_data = {
        "title": "共情需求标注-三分类",
        "description": "根据对话上下文判断共情需求类型。三个选项：需要共情、连续共情、用户情绪中性。",
        "label_config": label_config,
        "is_public": True,
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": "#FF69B4"
    }
    
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )
    
    if response.status_code == 201:
        project_id = response.json()['id']
        print(f"共情优先级标注项目创建成功！项目ID: {project_id}")
        return project_id
    else:
        print(f"项目创建失败: {response.status_code} - {response.text}")
        return None


def convert_empathy_priority_to_label_studio(data_path, max_size=200):
    """
    从指定文件随机选择200个ctx，转换为共情优先级标注格式
    只保留 msc_dict, pair_id, msg_idx 信息
    如果msc_dict长度大于23，则截取最后的23句话
    """
    print(f"开始处理数据: {data_path}")
    
    # 读取原始数据
    raw_data = tools.read_jsonl(data_path)
    print(f"原始数据量: {len(raw_data)}")
    
    # 随机选择指定数量的数据
    # if len(raw_data) > max_size:
    #     raw_data = random.sample(raw_data, max_size)
    #     print(f"随机选择了 {max_size} 条数据")
    
    dialogue_input_list = []
    counter = Counter()
    
    random.shuffle(raw_data)
    for item in tqdm(raw_data, desc="处理共情优先级标注数据"):

        # 检查必需字段
        if not item.get('msc_dict'):
            counter['no_msc_dict'] += 1
            continue
            
        # 从sample字段获取msg_idx，从info字段获取pair_id
        msg_idx = item.get('sample', {}).get('msg_idx') if item.get('sample') else item.get('msg_idx')
        pair_id = item.get('info', {}).get('pair_id') if item.get('info') else item.get('pair_id')
        
        if not msg_idx or not pair_id:
            counter['missing_required_fields'] += 1
            continue
        
        # 获取对话历史
        msc_dict = item['msc_dict']
        if not msc_dict[-1]['from_user']:
            counter['last_msg_not_user'] += 1
            continue
        
        # 如果msc_dict长度大于23，则截取最后的23句话
        if len(msc_dict) > 23:
            msc_dict = msc_dict[-23:]
        
        # 构建对话历史显示
        dialogue_history = []
        for i, msg in enumerate(msc_dict):
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', ''),
                "timestamp": msg.get('ts_ms', '')
            })
        
        # 构建信息字段
        info_text = f"pair_id: {pair_id}, msg_idx: {msg_idx}"
        
        # 创建标注任务
        task_data = {
            "data": {
                "msc_list": dialogue_history,
                "info": info_text,
                "pair_id": pair_id,
                "msg_idx": msg_idx
            }
        }
        
        dialogue_input_list.append(task_data)
        counter['success'] += 1
        if len(dialogue_input_list) >= max_size:
            break
    
    print(f"\n数据处理统计:")
    for key, value in counter.items():
        print(f"  {key}: {value}")
    
    print(f"\n成功处理 {len(dialogue_input_list)} 条数据")
    return dialogue_input_list


@script.command()
@click.argument('input_path', type=click.Path(exists=True))
@click.option('--max-size', '-m', type=int, default=200, help='随机选择的数据量，默认200')
def create_empathy_priority(input_path, max_size):
    """创建共情优先级标注项目并导入数据"""
    print("=== 共情优先级标注项目创建和数据导入 ===")
    
    # 1. 创建项目
    print("\n1. 创建Label Studio项目...")
    project_id = create_empathy_priority_project()
    if not project_id:
        print("项目创建失败，退出")
        return
    
    # 2. 转换数据
    print(f"\n2. 转换数据格式...")
    tasks = convert_empathy_priority_to_label_studio(input_path, max_size)
    if not tasks:
        print("数据转换失败，退出")
        return
    
    # 3. 导入任务
    print(f"\n3. 导入任务到项目 {project_id}...")
    
    # 批量导入任务
    batch_size = 50
    success = True
    for i in tqdm(range(0, len(tasks), batch_size), desc="导入任务"):
        batch = tasks[i:i+batch_size]
        
        response = requests.post(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
            headers={'Authorization': f'Token {API_KEY}'},
            json=batch
        )
        
        if response.status_code != 201:
            print(f"导入失败: {response.status_code} - {response.text}")
            success = False
            continue
    
    if success:
        print(f"\n🎉 共情优先级标注项目创建完成！")
        print(f"项目ID: {project_id}")
        print(f"访问地址: {LABEL_STUDIO_URL}/projects/{project_id}/")
        print(f"导入任务数: {len(tasks)}")
    else:
        print("任务导入失败")


def export_empathy_priority_annotations(project_id, output_path=None):
    """导出共情优先级标注项目的标注结果"""
    
    # 使用简单方式获取所有任务（参考 get_tasks_all 函数）
    api_params = {
        'project': project_id,
        'page_size': 1001,  # 设置足够大的页面大小来获取所有任务
        'fields': 'all',
    }
    
    response = requests.get(
        f'{LABEL_STUDIO_URL}/api/tasks/',
        headers={'Authorization': f'Token {API_KEY}'},
        params=api_params
    )
    
    if response.status_code != 200:
        print(f"获取项目任务失败: {response.status_code} - {response.text}")
        return None
    
    result = response.json()
    all_tasks = result.get('tasks', [])
    
    tasks = all_tasks
    print(f"项目 {project_id} 共有 {len(tasks)} 个任务")
    
    # 统计信息
    total_tasks = len(tasks)
    annotated_tasks = 0
    total_annotations = 0
    
    # 共情优先级统计
    empathy_priority_stats = Counter()
    
    export_data = []
    
    for task in tasks:
        task_id = task['id']
        task_data = task.get('data', {})
        
        # 获取标注结果
        annotations = task.get('annotations', [])
        
        if annotations:
            annotated_tasks += 1
            
            for annotation in annotations:
                total_annotations += 1
                
                # 提取标注的共情优先级
                annotation_empathy_category = ""
                annotation_notes = ""
                annotation_results = annotation.get('result', [])
                
                for result in annotation_results:
                    if result.get('from_name') == 'empathy_category' and result.get('type') == 'choices':
                        choices = result.get('value', {}).get('choices', [])
                        if choices:
                            annotation_empathy_category = choices[0]
                    elif result.get('from_name') == 'notes' and result.get('type') == 'textarea':
                        annotation_notes = result.get('value', {}).get('text', [""])[0]
                
                # 统计共情优先级
                if annotation_empathy_category:
                    empathy_priority_stats[annotation_empathy_category] += 1
                
                # 转换dialogue格式为msc_dict
                msc_list = task_data.get('msc_list', [])
                msc_dict = []
                for msg in msc_list:
                    msc_dict.append({
                        'from_user': True if msg.get('author', '') == "User" else False,
                        'text': msg.get('text', ''),
                        'ts_ms': msg.get('timestamp', 0)
                    })
                
                # 构建标注结果
                annotation_result = {
                    'task_id': task_id,
                    'msc_dict': msc_dict,
                    'info': task_data.get('info', ''),
                    'empathy_priority': annotation_empathy_category,
                    'notes': annotation_notes,
                    'annotation_created': annotation.get('created_at', ''),
                    'annotation_updated': annotation.get('updated_at', '')
                }
                
                export_data.append(annotation_result)
    
    # 输出统计信息
    print(f"\n共情优先级标注统计:")
    print(f"  总任务数: {total_tasks}")
    print(f"  已标注任务数: {annotated_tasks}")
    print(f"  总标注结果数: {total_annotations}")
    
    if total_tasks > 0:
        print(f"  任务标注完成率: {annotated_tasks/total_tasks*100:.1f}%")
    
    print(f"\n共情优先级分布:")
    for category, count in empathy_priority_stats.most_common():
        percentage = count/total_annotations*100 if total_annotations > 0 else 0
        print(f"  {category}: {count} ({percentage:.1f}%)")
    
    # 保存结果
    if output_path:
        if not output_path.endswith('.jsonl'):
            output_path = output_path.rsplit('.', 1)[0] + '.jsonl'
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in export_data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
        print(f"\n标注结果已导出到: {output_path}")
        print(f"💾 导出文件包含 {len(export_data)} 条标注结果")
    
    return export_data


if __name__ == "__main__":
    script()