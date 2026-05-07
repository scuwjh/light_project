#!/usr/bin/env python3
"""
通用Label Studio数据导入工具
支持任意jsonl数据格式的导入，包含msc_dict和自定义字段
"""
import collections
import os
import re
import sys
import json
import time
import html
import click
import requests
import xml.etree.ElementTree as ET
from tqdm import tqdm
from collections import Counter

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools

# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'a7609b112daeebc7d7c1cb30c92e118d4853e9e8'


def get_nested_value(data, path):
    """
    从嵌套字典中获取值，支持点分隔路径如 'origin_resp.response'
    """
    keys = path.split('.')
    value = data
    try:
        for key in keys:
            value = value[key]
        return value
    except (KeyError, TypeError):
        return None


WHEN_TAG_VIEW_STYLE = 'border: 1px solid #f0ad4e; border-radius: 5px; padding: 8px; margin: 8px 0;'


def slugify_label_value(value):
    """将标签值转换为安全的组件名称片段"""
    text = str(value or '').strip()
    text = re.sub(r'[^0-9a-zA-Z]+', '_', text)
    text = text.strip('_').lower()
    return text or 'choice'


def default_when_tag_name(value):
    """生成默认的 whenTag 组件名称"""
    return f"when_annotation_{slugify_label_value(value)}"


def sanitize_component_name(name, fallback):
    """确保组件名称只包含安全字符"""
    text = str(name or '').strip()
    if not text:
        return fallback
    text = re.sub(r'[^0-9a-zA-Z_]+', '_', text).strip('_')
    return text or fallback


def parse_shared_field_key(raw_key):
    """识别共享字段的配置键"""
    if not raw_key:
        return None
    key = str(raw_key).strip()
    if not key:
        return None
    if key.startswith('@'):
        return key[1:].strip()
    if key.startswith('field.'):
        return key.split('.', 1)[1].strip()
    if key.startswith('field:'):
        return key.split(':', 1)[1].strip()
    if key.startswith('[') and key.endswith(']') and len(key) > 2:
        return key[1:-1].strip()
    return None


def build_component_name(base_name, label_value, fallback=None):
    """根据基础名称和标签值构造唯一组件名"""
    fallback = fallback or default_when_tag_name(label_value)
    slug = slugify_label_value(label_value)
    if base_name:
        template = str(base_name).strip()
        if not template:
            return fallback
        try:
            if '{label}' in template:
                candidate = template.format(label=slug)
            else:
                candidate = f"{template}_{slug}"
        except Exception:
            candidate = f"{template}_{slug}"
        return sanitize_component_name(candidate, fallback)
    return fallback


def ensure_choice_list(value):
    """将配置值统一转换为字符串列表"""
    if value is None:
        return []
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        parts = re.split(r'[|,]', raw)
        return [part.strip() for part in parts if part.strip()]
    if isinstance(value, (list, tuple, set)):
        result = []
        for item in value:
            text = str(item).strip()
            if text:
                result.append(text)
        return result
    raise ValueError('when-tag-choices 的取值只能是字符串或列表')


def parse_when_tag_choices_option(option_value):
    """
    解析 when-tag-choices 参数，返回 {'per_label': {...}, 'default_entry': {...}, 'shared_fields': {...}}
    支持 JSON、文件路径或自定义字符串格式:
        - JSON:
            {
               "label": ["choiceA", "choiceB"],
               "__default__": {"choices": ["foo", "bar"], "name": "common_field"},
               "field.test": ["baseline", "label"],
               "fields": {"reward": ["positive", "negative"]}
            }
        - 字符串:
            "label1:choiceA|choiceB;[field_name]:baseline|label" 或 "baseline,label,prediction"
    """
    settings = {'per_label': {}, 'default_entry': None, 'shared_fields': {}}
    if not option_value:
        return settings

    raw_value = str(option_value).strip()
    if not raw_value:
        return settings

    if os.path.exists(raw_value):
        with open(raw_value, 'r', encoding='utf-8') as fp:
            raw_value = fp.read().strip()
            if not raw_value:
                return settings

    parsed = None
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError:
        parsed = None

    per_label = {}
    default_entry = None
    shared_fields = {}

    def to_entry(value):
        if isinstance(value, dict):
            choices_source = value.get('choices') or value.get('options')
            choices = ensure_choice_list(choices_source)
            if not choices:
                return None
            entry = {'choices': choices}
            if value.get('name'):
                entry['name'] = str(value['name']).strip()
            elif value.get('field'):
                entry['name'] = str(value['field']).strip()
            return entry
        choices = ensure_choice_list(value)
        if not choices:
            return None
        return {'choices': choices}

    def store_default(entry):
        nonlocal default_entry
        if entry and entry.get('choices'):
            default_entry = entry

    def store_per_label(label_key, entry):
        key = str(label_key).strip()
        if not key or not entry or not entry.get('choices'):
            return
        per_label[key] = entry

    def store_shared(field_key, entry):
        key = str(field_key).strip()
        if not key or not entry or not entry.get('choices'):
            return
        shared_fields[key] = entry

    def handle_fields_value(value):
        if isinstance(value, dict):
            for field_key, field_value in value.items():
                entry = to_entry(field_value)
                if entry and not entry.get('name'):
                    entry['name'] = field_key
                store_shared(field_key, entry)
            return
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    entry = to_entry(item)
                    field_name = item.get('name') or item.get('field')
                    if entry and field_name:
                        store_shared(field_name, entry)
            return
        entry = to_entry(value)
        if entry:
            field_name = entry.get('name') or 'field'
            store_shared(field_name, entry)

    if parsed is not None:
        if isinstance(parsed, dict):
            for key, value in parsed.items():
                key_str = str(key).strip()
                lowered = key_str.lower()
                if lowered in {'__default__', 'default', 'all'}:
                    store_default(to_entry(value))
                    continue
                if lowered in {'fields', '__fields__', 'shared', '__shared__'}:
                    handle_fields_value(value)
                    continue
                shared_key = parse_shared_field_key(key_str)
                if shared_key:
                    entry = to_entry(value)
                    if entry and not entry.get('name'):
                        entry['name'] = shared_key
                    store_shared(shared_key, entry)
                else:
                    store_per_label(key_str, to_entry(value))
        elif isinstance(parsed, list):
            store_default({'choices': ensure_choice_list(parsed)})
        elif isinstance(parsed, str):
            store_default({'choices': ensure_choice_list(parsed)})
        else:
            raise ValueError('when-tag-choices 只能是JSON对象/数组或格式化字符串')
    else:
        segments = [seg.strip() for seg in raw_value.split(';') if seg.strip()]
        mapped = False
        for seg in segments:
            sep = None
            if ':' in seg:
                sep = ':'
            elif '=' in seg:
                sep = '='
            if sep:
                key, value = seg.split(sep, 1)
                key = key.strip()
                value = value.strip()
                lowered = key.lower()
                entry = to_entry(value)
                if lowered in {'__default__', 'default', 'all'}:
                    store_default(entry)
                    mapped = True
                    continue
                shared_key = parse_shared_field_key(key)
                if shared_key:
                    if entry and not entry.get('name'):
                        entry['name'] = shared_key
                    store_shared(shared_key, entry)
                else:
                    store_per_label(key, entry)
                mapped = True
            else:
                store_default({'choices': ensure_choice_list(seg)})
        if not mapped and not default_entry:
            store_default({'choices': ensure_choice_list(raw_value)})

    settings['per_label'] = per_label
    settings['default_entry'] = default_entry
    settings['shared_fields'] = shared_fields
    return settings


def normalize_when_tag_settings(settings):
    """统一 whenTag 设置结构"""
    if settings and isinstance(settings, dict) and settings.get('_normalized'):
        return settings

    base = {
        'per_label': {},
        'default_entry': None,
        'shared_fields': {},
        'default_choices': [],
        '_normalized': True
    }

    if not settings or not isinstance(settings, dict):
        return base

    per_label_cfg = settings.get('per_label') or {}
    for label, entry_value in per_label_cfg.items():
        if isinstance(entry_value, (list, tuple)):
            entries = entry_value
        else:
            entries = [entry_value]
        for entry in entries:
            if entry is None:
                continue
            if isinstance(entry, dict):
                choices = ensure_choice_list(entry.get('choices'))
                name_override = entry.get('name')
            else:
                choices = ensure_choice_list(entry)
                name_override = None
            if not choices:
                continue
            component_name = sanitize_component_name(
                name_override,
                default_when_tag_name(label)
            )
            base.setdefault('per_label', {}).setdefault(label, []).append({
                'choices': choices,
                'name': component_name
            })

    default_entry = settings.get('default_entry')
    if not default_entry:
        legacy_default = settings.get('default_choices')
        if legacy_default:
            default_entry = {'choices': ensure_choice_list(legacy_default)}

    if default_entry:
        if isinstance(default_entry, dict):
            default_choices = ensure_choice_list(default_entry.get('choices'))
            base_name = default_entry.get('name')
        else:
            default_choices = ensure_choice_list(default_entry)
            base_name = None
        if default_choices:
            base['default_entry'] = {
                'choices': default_choices,
                'base_name': sanitize_component_name(base_name, base_name) if base_name else None
            }
            base['default_choices'] = default_choices

    shared_cfg = settings.get('shared_fields') or {}
    for field_key, entry in shared_cfg.items():
        field_name = str(field_key).strip()
        if not field_name:
            continue
        if isinstance(entry, dict):
            choices = ensure_choice_list(entry.get('choices'))
            base_name = entry.get('name')
        else:
            choices = ensure_choice_list(entry)
            base_name = None
        if not choices:
            continue
        fallback_base = f"when_field_{slugify_label_value(field_name)}"
        base['shared_fields'][field_name] = {
            'field_key': field_name,
            'choices': choices,
            'base_name': sanitize_component_name(base_name, fallback_base)
        }

    return base


def resolve_when_tag_entries(label_value, settings, include_shared=False):
    """根据标签值返回 whenTag 配置列表"""
    normalized = normalize_when_tag_settings(settings)
    entries = []

    per_label_entries = normalized['per_label'].get(label_value, [])
    for entry in per_label_entries:
        if not entry.get('choices'):
            continue
        entries.append({
            'choices': list(entry['choices']),
            'name': entry.get('name') or default_when_tag_name(label_value)
        })

    if not per_label_entries:
        default_entry = normalized.get('default_entry')
        if default_entry and default_entry.get('choices'):
            fallback = default_when_tag_name(label_value)
            base_name = default_entry.get('base_name')
            name = build_component_name(base_name, label_value, fallback)
            entries.append({
                'choices': list(default_entry['choices']),
                'name': name
            })

    if include_shared:
        for field_entry in normalized.get('shared_fields', {}).values():
            entries.append({
                'choices': list(field_entry.get('choices', [])),
                'name': build_shared_field_component_name(field_entry, label_value),
                'field_key': field_entry.get('field_key')
            })

    return entries


def build_shared_field_component_name(field_entry, label_value):
    """为共享字段生成具体组件名"""
    if not field_entry:
        return default_when_tag_name(label_value)
    field_key = field_entry.get('field_key') or 'field'
    fallback_base = f"{field_key}_{slugify_label_value(label_value)}"
    fallback = sanitize_component_name(fallback_base, default_when_tag_name(label_value))
    base_name = field_entry.get('base_name') or field_key
    return build_component_name(base_name, label_value, fallback)


def get_project_detail(project_id):
    """获取 Label Studio 项目详情"""
    try:
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}',
            headers={'Authorization': f'Token {API_KEY}'},
            timeout=30
        )
    except requests.RequestException as exc:
        print(f"获取项目 {project_id} 详情失败: {exc}")
        return None

    if response.status_code != 200:
        print(f"获取项目 {project_id} 详情失败: {response.status_code} - {response.text}")
        return None

    return response.json()


def parse_label_config_for_when_tags(label_config):
    """从 label_config 中提取 whenTag 结构"""
    if not label_config:
        return None

    try:
        root = ET.fromstring(label_config)
    except ET.ParseError as exc:
        print(f"解析 label_config 失败: {exc}")
        return None

    per_label = {}
    shared_fields = {}

    def infer_field_key_from_name(choices_name, choice_value):
        if not choices_name:
            return None
        slug = slugify_label_value(choice_value)
        suffix_candidates = [
            f"_{slug}",
            f"-{slug}",
            f"__{slug}",
            f".{slug}"
        ]
        for suffix in suffix_candidates:
            if choices_name.endswith(suffix) and len(choices_name) > len(suffix):
                return choices_name[:-len(suffix)]
        return choices_name

    for view in root.iter('View'):
        if view.get('whenTagName') != 'annotation':
            continue
        when_choice_value = (view.get('whenChoiceValue') or '').strip()
        if not when_choice_value:
            continue

        header_value = None
        choices_node = None

        for child in view:
            if child.tag == 'Header' and header_value is None:
                header_raw = (child.get('value') or '').strip()
                header_value = header_raw.rstrip(':：')
            if child.tag == 'Choices':
                choices_node = child
                break

        if choices_node is None:
            choices_node = view.find('.//Choices')
        if choices_node is None:
            continue

        option_values = []
        for choice_node in choices_node.findall('.//Choice'):
            value = choice_node.get('value')
            if value:
                option_values.append(value)
        if not option_values:
            continue

        entry = {'choices': option_values}
        choices_name = choices_node.get('name')
        if choices_name:
            entry['name'] = choices_name

        field_key = None
        if header_value and header_value != when_choice_value:
            field_key = header_value
        if not field_key:
            inferred_key = infer_field_key_from_name(choices_name, when_choice_value)
            field_key = inferred_key

        if field_key:
            base_name = inferred_key or field_key
            sanitized_base = sanitize_component_name(base_name, field_key)
            if field_key not in shared_fields:
                shared_fields[field_key] = {
                    'choices': option_values,
                    'name': sanitized_base
                }
        else:
            per_label.setdefault(when_choice_value, []).append(entry)

    if not per_label and not shared_fields:
        return None

    return {
        'per_label': per_label,
        'shared_fields': shared_fields
    }


def infer_when_tag_settings_from_project(project_id):
    """自动从项目配置推断 whenTag 设置"""
    project_detail = get_project_detail(project_id)
    if not project_detail:
        return None
    label_config = project_detail.get('label_config')
    inferred = parse_label_config_for_when_tags(label_config)
    if not inferred:
        return None
    return normalize_when_tag_settings(inferred)


def create_generic_project(title, description, label_choices, multi_select=False, field_mappings=None, when_tag_settings=None):
    """
    创建通用Label Studio项目
    
    Args:
        title: 项目标题
        description: 项目描述
        label_choices: 标注选项列表
        multi_select: 是否多选（True为多选，False为单选）
        field_mappings: 字段映射字典，如 {'res': '新的私信输出'}
        when_tag_settings: whenTag 逻辑配置，使用 parse_when_tag_choices_option 的返回值
    """
    when_tag_settings = normalize_when_tag_settings(when_tag_settings)
    # 构建显示字段
    view_fields = ['<View>']
    view_fields.append(f'  <Header value="{title}" />')
    
    # 添加对话历史显示
    view_fields.append('''
  <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
    <Header value="对话历史:" />
    <Paragraphs name="dialogue" value="$msc_list" layout="dialogue" />
  </View>
    ''')
    
    # 添加自定义字段显示
    if field_mappings:
        for i, (field_key, field_name) in enumerate(field_mappings.items()):
            bg_colors = ['#e8f4f8', '#fff3cd', '#f0fff0', '#ffe4e1', '#e6e6fa']
            bg_color = bg_colors[i % len(bg_colors)]
            
            view_fields.append(f'''
  <View style="padding: 15px; background-color: {bg_color}; border-radius: 8px; margin: 20px 0;">
    <Header value="{field_name}:" />
    <Text name="{field_key}_text" value="${field_key}" />
  </View>
            ''')
    
    # 添加标注选择
    choice_type = "multiple" if multi_select else "single"
    view_fields.append(f'''
  <View>
    <Header value="请选择标注:" style="font-size: 18px; font-weight: bold; color: #333;" />
    <Choices name="annotation" toName="dialogue" required="true" choice="{choice_type}" showInline="false">''')
    
    colors = ['#FFE4E1', '#E6E6FA', '#F0FFF0', '#FFF8DC', '#FFCCCC', '#E0FFFF', '#F5F5DC']
    for i, choice in enumerate(label_choices):
        color = colors[i % len(colors)]
        choice_value = html.escape(choice, quote=True)
        view_fields.append(
            f'      <Choice value="{choice_value}" style="background-color: {color}; padding: 10px; margin: 5px; border-radius: 5px;"/>'
        )
    
    view_fields.append('    </Choices>')
    view_fields.append('  </View>')

    shared_fields = when_tag_settings.get('shared_fields', {})

    # 添加 whenTag 逻辑
    for choice in label_choices:
        when_choice_value = html.escape(choice, quote=True)
        entries = resolve_when_tag_entries(choice, when_tag_settings)
        for entry in entries:
            when_name = sanitize_component_name(entry.get('name'), default_when_tag_name(choice))
            choice_lines = []
            for option in entry['choices']:
                option_value = html.escape(option, quote=True)
                choice_lines.append(f'      <Choice value="{option_value}" />')
            if not choice_lines:
                continue
            choices_body = '\n'.join(choice_lines)
            view_fields.append(f'''
  <View whenTagName="annotation" visibleWhen="choice-selected" whenChoiceValue="{when_choice_value}" style="{WHEN_TAG_VIEW_STYLE}">
    <Choices name="{when_name}" toName="dialogue" showInline="true">
{choices_body}
    </Choices>
  </View>''')

        if shared_fields:
            for field_key, field_entry in shared_fields.items():
                shared_name = build_shared_field_component_name(field_entry, choice)
                shared_choice_lines = []
                for option in field_entry.get('choices', []):
                    option_value = html.escape(option, quote=True)
                    shared_choice_lines.append(f'      <Choice value="{option_value}" />')
                if not shared_choice_lines:
                    continue
                shared_choices_body = '\n'.join(shared_choice_lines)
                header_display = str(choice)
                header_text = html.escape(header_display, quote=True)
                view_fields.append(f'''
  <View whenTagName="annotation" visibleWhen="choice-selected" whenChoiceValue="{when_choice_value}" style="{WHEN_TAG_VIEW_STYLE}">
    <Header value="{header_text}" />
    <Choices name="{shared_name}" toName="dialogue" showInline="true">
{shared_choices_body}
    </Choices>
  </View>''')
    
    # 添加备注框
    view_fields.append('''
  <TextArea name="notes" toName="dialogue" 
            placeholder="如果有任何备注或问题，请在这里记录..." 
            rows="3" 
            maxSubmissions="1" 
            showSubmitButton="false" />
</View>''')
    
    label_config = '\n'.join(view_fields)
    
    project_data = {
        "title": title,
        "description": description,
        "label_config": label_config,
        "is_public": True,
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": "#6190e2"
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


def convert_generic_data_to_label_studio(data_path, path_list, field_mappings, max_size=None, format_json=False):
    """
    将通用jsonl数据转换为Label Studio格式

    Args:
        data_path: 输入数据路径
        path_list: 需要提取的字段路径列表
        field_mappings: 字段映射字典
        max_size: 最大处理数据量
        format_json: 对于非字符串类型的字段值，使用JSON格式化显示
    """
    print(f"开始处理数据: {data_path}")
    raw_data = tools.read_jsonl(data_path)

    if max_size:
        raw_data = raw_data[:max_size]
        print(f"选择了前 {len(raw_data)} 条数据（保持原始顺序）")
    
    label_studio_data = []
    counter = Counter()
    
    for item in tqdm(raw_data, desc="转换数据"):
        # 检查必需的msc_dict字段
        if not item.get('msc_dict'):
            counter['no_msc_dict'] += 1
            continue
        
        # 构建对话历史
        msc_dict = item['msc_dict']
        dialogue_history = []
        
        for msg in msc_dict:
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
            
            # 在author名称中标记是否为私信
            if msg.get('is_easy', False):
                author += " [私信]"
            
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', ''),
                "timestamp": msg.get('ts_ms', '')
            })
        
        # 构建数据项
        data_item = {
            'msc_list': dialogue_history
        }
        
        # 提取path_list中指定的字段
        valid_item = True
        for path in path_list:
            value = get_nested_value(item, path)
            if value is None:
                counter[f'missing_{path}'] += 1
                valid_item = False
                break

            # 处理字段值：如果不是字符串且启用了format_json，则进行JSON格式化
            if format_json and not isinstance(value, str):
                formatted_value = json.dumps(value, ensure_ascii=False, indent=2)
            else:
                formatted_value = str(value)

            data_item[path.replace('.', '_')] = formatted_value  # 替换点号避免Label Studio解析问题

        if not valid_item:
            continue
        
        label_studio_data.append(data_item)
        counter['success'] += 1
    
    print("\n数据转换统计:")
    for key, count in counter.items():
        print(f"  {key}: {count}")
    
    return label_studio_data


def import_tasks_to_project(project_id, data):
    """将任务数据导入到Label Studio项目"""
    print(f"开始导入 {len(data)} 条数据到项目 {project_id}...")
    
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
        headers={'Authorization': f'Token {API_KEY}'},
        json=data
    )
    
    if response.status_code == 201:
        result = response.json()
        print(f"数据导入成功！")
        if 'task_count' in result:
            print(f"成功导入 {result['task_count']} 个任务")
        return True
    else:
        print(f"数据导入失败: {response.status_code} - {response.text}")
        return False


def get_all_tasks_with_annotations(project_id):
    """
    获取项目中所有任务和标注结果（使用分页）
    
    Args:
        project_id: Label Studio项目ID
        
    Returns:
        list: 包含所有任务和标注的列表
    """
    print(f"开始获取项目 {project_id} 的所有任务和标注...")
    
    all_tasks = []
    page = 1
    page_size = 100
    total_fetched = 0
    
    while True:
        params = {
            'project': project_id,
            'page': page,
            'page_size': page_size,
            'fields': 'all'  # 获取所有字段包括标注
        }
        
        print(f"正在获取第 {page} 页数据（每页 {page_size} 条）...")
        
        try:
            response = requests.get(
                f'{LABEL_STUDIO_URL}/api/tasks/',
                headers={'Authorization': f'Token {API_KEY}'},
                params=params,
                timeout=30
            )
            
            if response.status_code != 200:
                print(f"API请求失败: {response.status_code} - {response.text}")
                break
                
            result = response.json()
            
            # Label Studio API返回格式：{'tasks': [...], 'total': N, ...}
            tasks = result.get('tasks', [])
            total_count = result.get('total', 0)
            
            if not tasks:
                print("未找到更多任务，获取完成")
                break
                
            all_tasks.extend(tasks)
            total_fetched += len(tasks)
            
            print(f"  本页获取 {len(tasks)} 条任务，累计 {total_fetched}/{total_count}")
            
            # 检查是否已获取完所有数据
            if len(tasks) < page_size or total_fetched >= total_count:
                print("所有任务获取完成")
                break
                
            page += 1
            
            # 防止无限循环的安全检查
            if page > 1000:
                print("警告：已达到最大页数限制(1000)，停止获取")
                break
                
            # 添加短暂延迟避免API限频
            time.sleep(0.1)
            
        except requests.RequestException as e:
            print(f"网络请求错误: {e}")
            break
        except Exception as e:
            print(f"数据处理错误: {e}")
            break
    
    print(f"✅ 任务获取完成，总计 {len(all_tasks)} 个任务")
    return all_tasks


def convert_exported_data(tasks_data, project_id=None, when_tag_settings=None):
    """
    转换导出的数据格式，将msc_list转换为msc_dict，统一标注格式

    Args:
        tasks_data: 从Label Studio API获取的原始任务数据
        project_id: Label Studio项目ID，用于生成标注链接
        when_tag_settings: whenTag 配置，用于解析附加选项

    Returns:
        list: 转换后的标准化数据列表
    """
    print("开始转换导出数据格式...")
    
    converted_data = []
    stats = Counter()
    
    when_tag_settings = normalize_when_tag_settings(when_tag_settings)

    for task in tqdm(tasks_data, desc="转换数据格式"):
        try:
            # 获取任务数据
            task_data = task.get('data', {})
            
            # 初始化转换后的数据项
            converted_item = {}
            
            # 1. 转换msc_list为msc_dict格式
            if 'msc_list' in task_data:
                msc_list = task_data.get('msc_list', [])
                msc_dict = []
                
                for msg in msc_list:
                    author = msg.get('author', '')
                    text = msg.get('text', '')
                    
                    # 转换author为from_user布尔值
                    from_user = author == 'User'
                    
                    msc_dict.append({
                        'from_user': from_user,
                        'text': text
                    })
                
                converted_item['msc_dict'] = msc_dict
                stats['msc_dict_converted'] += 1
            
            # 2. 保留其他原始数据字段（除了msc_list）
            for key, value in task_data.items():
                if key != 'msc_list':
                    # 将点分隔的字段名还原（如 'res_think' -> 'res.think'）
                    if '_' in key and '.' not in key:
                        # 这里暂时保持原样，可根据需要调整
                        converted_item[key] = value
                    else:
                        converted_item[key] = value
            
            # 3. 处理标注结果
            annotations = task.get('annotations', [])
            if annotations:
                # 获取最新的标注（通常是最后一个）
                latest_annotation = annotations[-1]
                annotation_result = latest_annotation.get('result', [])
                
                if annotation_result:
                    result_by_name = {}
                    for single_result in annotation_result:
                        from_name = single_result.get('from_name')
                        if from_name:
                            result_by_name[from_name] = single_result

                    annotation_entry = result_by_name.get('annotation')
                    if annotation_entry:
                        choices = annotation_entry.get('value', {}).get('choices', [])
                        if choices:
                            converted_item['annotation_result'] = choices
                            stats['with_annotation'] += 1

                    notes_entry = result_by_name.get('notes')
                    if notes_entry:
                        notes = notes_entry.get('value', {}).get('text', [''])
                        if notes and notes[0].strip():
                            converted_item['annotation_notes'] = notes[0].strip()
                            stats['with_notes'] += 1

                    # 解析 whenTag 附加选项
                    annotation_choices = converted_item.get('annotation_result', [])
                    if annotation_choices:
                        when_tag_results = {}
                        for choice_value in annotation_choices:
                            entries = resolve_when_tag_entries(choice_value, when_tag_settings)
                            if not entries:
                                continue
                            entry = entries[0]
                            from_name = entry['name']
                            extra_result = result_by_name.get(from_name)
                            if not extra_result:
                                continue
                            extra_choices = extra_result.get('value', {}).get('choices', [])
                            if extra_choices:
                                when_tag_results[choice_value] = extra_choices
                        if when_tag_results:
                            converted_item['annotation_when_tags'] = when_tag_results

                        shared_field_results = {}
                        shared_fields = when_tag_settings.get('shared_fields', {})
                        for field_key, field_entry in shared_fields.items():
                            field_values = {}
                            for choice_value in annotation_choices:
                                shared_name = build_shared_field_component_name(field_entry, choice_value)
                                extra_result = result_by_name.get(shared_name)
                                if not extra_result:
                                    continue
                                extra_choices = extra_result.get('value', {}).get('choices', [])
                                if extra_choices:
                                    field_values[choice_value] = extra_choices
                            if field_values:
                                shared_field_results[field_key] = field_values
                        if shared_field_results:
                            converted_item['annotation_when_tag_fields'] = shared_field_results
                
                # 添加标注元数据
                converted_item['annotation_meta'] = {
                    'annotation_id': latest_annotation.get('id'),
                    'created_at': latest_annotation.get('created_at'),
                    'updated_at': latest_annotation.get('updated_at'),
                    'completed_by': latest_annotation.get('completed_by')
                }
                
            # 4. 添加任务元数据
            task_id = task.get('id')
            converted_item['task_meta'] = {
                'task_id': task_id,
                'created_at': task.get('created_at'),
                'updated_at': task.get('updated_at'),
                'is_labeled': len(annotations) > 0,
                'annotations_count': len(annotations)
            }

            # 5. 添加 Label Studio 标注链接
            if project_id and task_id:
                converted_item['ls_link'] = f"{LABEL_STUDIO_URL}/projects/{project_id}/data?task={task_id}"
            
            converted_data.append(converted_item)
            stats['success'] += 1
            
        except Exception as e:
            print(f"转换任务数据时出错: {e}")
            stats['error'] += 1
            continue
    
    # 输出转换统计
    print("\n数据转换统计:")
    for key, count in stats.items():
        print(f"  {key}: {count}")
    
    print(f"✅ 数据转换完成，成功转换 {stats['success']} 条数据")
    return converted_data


def export_annotations_from_project(project_id, output_path=None, include_incomplete=False, when_tag_settings=None):
    """
    从Label Studio项目导出标注结果
    
    Args:
        project_id: Label Studio项目ID
        output_path: 输出文件路径（可选，默认自动生成）
        include_incomplete: 是否包含未完成标注的任务
        when_tag_settings: whenTag 配置，用于解析导出的附加选择
        
    Returns:
        str: 导出文件的路径，如果失败返回None
    """
    print(f"=== 开始导出项目 {project_id} 的标注结果 ===")
    
    try:
        # 1. 创建输出目录
        label_tmp_dir = "./label_tmp"
        if not os.path.exists(label_tmp_dir):
            os.makedirs(label_tmp_dir)
            print(f"创建输出目录: {label_tmp_dir}")
        
        # 2. 生成输出文件路径
        if not output_path:
            from datetime import datetime
            timestamp = datetime.now().strftime("%m%d")
            output_path = os.path.join(label_tmp_dir, f"export_project_{project_id}_{timestamp}.jsonl")
        
        print(f"导出文件路径: {output_path}")
        
        # 3. 获取所有任务和标注
        tasks_data = get_all_tasks_with_annotations(project_id)
        
        if not tasks_data:
            print("❌ 未获取到任务数据")
            return None
        
        # 4. 过滤任务（如果不包含未完成的）
        if not include_incomplete:
            original_count = len(tasks_data)
            tasks_data = [task for task in tasks_data if task.get('annotations')]
            filtered_count = len(tasks_data)
            print(f"过滤后保留 {filtered_count}/{original_count} 个已标注任务")
        
        if not tasks_data:
            print("❌ 没有符合条件的任务数据")
            return None
        
        # 5. 转换数据格式
        converted_data = convert_exported_data(tasks_data, project_id=project_id, when_tag_settings=when_tag_settings)
        
        if not converted_data:
            print("❌ 数据转换失败")
            return None
        
        # 6. 保存到文件
        print(f"开始保存数据到文件: {output_path}")
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in converted_data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
        
        # 7. 验证文件
        if os.path.exists(output_path):
            file_size = os.path.getsize(output_path)
            print(f"✅ 导出完成！")
            print(f"   文件路径: {output_path}")
            print(f"   数据量: {len(converted_data)} 条")
            print(f"   文件大小: {file_size / 1024:.2f} KB")
            
            # 显示统计信息
            annotated_count = sum(1 for item in converted_data if item.get('task_meta', {}).get('is_labeled'))
            completion_rate = (annotated_count / len(converted_data)) * 100 if len(converted_data) > 0 else 0
            
            print(f"   标注完成率: {annotated_count}/{len(converted_data)} ({completion_rate:.1f}%)")
            
            return output_path
        else:
            print("❌ 文件保存失败")
            return None
            
    except Exception as e:
        print(f"❌ 导出过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        return None


def interactive_field_mapping(path_list):
    """交互式字段映射"""
    print("\n=== 交互式字段映射 ===")
    print("请为每个字段指定在前端显示的名称：")
    
    field_mappings = {}
    for path in path_list:
        display_name = input(f"字段 '{path}' 的显示名称: ").strip()
        if not display_name:
            display_name = path
        field_mappings[path.replace('.', '_')] = display_name
    
    return field_mappings


@script.command('create-project')
@click.argument('input_path', type=click.Path(exists=True))
@click.option('--path-list', '-p', required=True, help='需要导入的字段路径，用逗号分隔，如: res,think,origin_resp.response')
@click.option('--map-val', is_flag=True, help='启用交互式字段映射')
@click.option('--label-choices', '-l', required=True, help='标注选项，用逗号分隔，如: 新的私信更好,旧的私信更好,新的私信有badcase')
@click.option('--multi-select', is_flag=True, help='启用多选标注（默认为单选）')
@click.option('--max-size', '-m', type=int, help='最大导入数据量')
@click.option('--title', '-t', default='通用标注项目', help='项目标题')
@click.option('--description', '-d', default='通用数据标注项目', help='项目描述')
@click.option('--format-json', is_flag=True, help='对于非字符串类型的字段值，使用JSON格式化显示（indent=2）')
@click.option('--when-tag-choices', help='为标注选项配置 whenTag 附加选择。支持 JSON、文件、"label1:a|b" 以及 "[field_name]:baseline|prediction"（对所有choice复用）的格式。')
def create_project(input_path, path_list, map_val, label_choices, multi_select, max_size, title, description, format_json, when_tag_choices):
    """创建通用Label Studio标注项目并导入数据"""
    
    print("=== 通用Label Studio项目创建和数据导入 ===")
    
    # 解析参数
    path_list = [p.strip() for p in path_list.split(',')]
    label_choices = [c.strip() for c in label_choices.split(',')]
    
    print(f"输入文件: {input_path}")
    print(f"提取字段: {path_list}")
    print(f"标注选项: {label_choices}")
    print(f"标注方式: {'多选' if multi_select else '单选'}")
    if max_size:
        print(f"最大数据量: {max_size}")
    
    # 处理字段映射
    field_mappings = None
    if map_val:
        field_mappings = interactive_field_mapping(path_list)
    else:
        # 默认使用字段路径作为显示名称
        field_mappings = {path.replace('.', '_'): path for path in path_list}
    
    print(f"\n字段映射: {field_mappings}")

    try:
        parsed_when_tag = parse_when_tag_choices_option(when_tag_choices)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint='--when-tag-choices')

    when_tag_settings = normalize_when_tag_settings(parsed_when_tag)
    has_when_tag = bool(
        when_tag_settings['per_label']
        or when_tag_settings.get('default_entry')
        or when_tag_settings.get('shared_fields')
    )
    if has_when_tag:
        preview = {
            'per_label': when_tag_settings['per_label'],
            'default_entry': when_tag_settings.get('default_entry'),
            'shared_fields': when_tag_settings.get('shared_fields')
        }
        print("whenTag配置: " + json.dumps(preview, ensure_ascii=False))
    else:
        print("whenTag配置: 未开启")
    
    # 1. 转换数据
    print("\n1. 转换数据格式...")
    label_studio_data = convert_generic_data_to_label_studio(
        data_path=input_path,
        path_list=path_list,
        field_mappings=field_mappings,
        max_size=max_size,
        format_json=format_json
    )
    
    if not label_studio_data:
        print("没有有效数据可导入，跳过项目创建")
        return
    
    # 2. 创建项目
    print("\n2. 创建Label Studio项目...")
    project_id = create_generic_project(
        title=title,
        description=description,
        label_choices=label_choices,
        multi_select=multi_select,
        field_mappings=field_mappings,
        when_tag_settings=when_tag_settings
    )
    
    if not project_id:
        print("项目创建失败，退出")
        return
    
    # 3. 导入数据
    print("\n3. 导入数据到项目...")
    success = import_tasks_to_project(project_id, label_studio_data)
    
    if success:
        print(f"\n✅ 项目创建和数据导入完成！")
        print(f"项目ID: {project_id}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}")
        print(f"导入数据量: {len(label_studio_data)}")
    else:
        print("\n❌ 数据导入失败")


@script.command('export-annotations')
@click.option('--project-id', '-p', required=True, type=int, help='Label Studio项目ID')
@click.option('--output-path', '-o', help='输出文件路径（可选，默认自动生成）')
@click.option('--include-incomplete', default=False, help='包含未完成标注的任务（默认只导出已标注任务）')
@click.option('--when-tag-choices', help='导出时解析 whenTag 附加选项，格式与 create 命令一致')
def export_annotations(project_id, output_path, include_incomplete, when_tag_choices):
    """导出Label Studio项目的标注结果"""
    
    print("=== Label Studio标注结果导出工具 ===")
    print(f"项目ID: {project_id}")
    print(f"包含未完成标注: {'是' if include_incomplete else '否'}")
    
    if output_path:
        print(f"指定输出路径: {output_path}")
    else:
        print("输出路径: 自动生成")
    
    # 调用导出函数
    try:
        parsed_when_tag = parse_when_tag_choices_option(when_tag_choices)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint='--when-tag-choices')

    when_tag_settings = normalize_when_tag_settings(parsed_when_tag)
    has_when_tag = bool(
        when_tag_settings['per_label']
        or when_tag_settings.get('default_entry')
        or when_tag_settings.get('shared_fields')
    )
    if has_when_tag:
        preview = {
            'per_label': when_tag_settings['per_label'],
            'default_entry': when_tag_settings.get('default_entry'),
            'shared_fields': when_tag_settings.get('shared_fields')
        }
        print("whenTag解析配置: " + json.dumps(preview, ensure_ascii=False))
    else:
        auto_settings = infer_when_tag_settings_from_project(project_id)
        if auto_settings:
            when_tag_settings = auto_settings
            has_when_tag = True
            preview = {
                'per_label': when_tag_settings['per_label'],
                'default_entry': when_tag_settings.get('default_entry'),
                'shared_fields': when_tag_settings.get('shared_fields')
            }
            print("whenTag解析配置: 自动从项目推断 " + json.dumps(preview, ensure_ascii=False))

    result_path = export_annotations_from_project(
        project_id=project_id,
        output_path=output_path,
        include_incomplete=include_incomplete,
        when_tag_settings=when_tag_settings
    )
    
    if result_path:
        print(f"\n🎉 导出成功！")
        print(f"文件位置: {os.path.abspath(result_path)}")
        print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}")
    else:
        print(f"\n❌ 导出失败！请检查项目ID和网络连接")
        return

    data = tools.load_jsonl(result_path)
    key2counter = collections.defaultdict(Counter)
    for item in data:
        if 'annotation_result' not in item:
            continue
        key2counter['annotation'][str(item.get('annotation_result', {}))] += 1
        if has_when_tag:
            for k, v in item.get('annotation_when_tags', {}).items():
                key2counter[k][str(v)] += 1
    for k, counter in key2counter.items():
        tools.rich_print_counter(counter, title=k)


@script.command()
def test():
    """测试命令"""
    print("通用Label Studio导入工具测试成功!")
    print("使用方法:")
    print("  python generic_label_studio.py create-project [options] INPUT_PATH")
    print("")
    print("示例:")
    print("  python generic_label_studio.py create-project /path/to/data.jsonl \\")
    print("    --path-list 'res,think,origin_resp.response' \\")
    print("    --label-choices '新的私信更好,旧的私信更好,新的私信有badcase' \\")
    print("    --multi-select \\")
    print("    --max-size 1000 \\")
    print("    --map-val")


if __name__ == '__main__':
    script()
