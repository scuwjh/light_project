from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, Optional
import json
import os
from datetime import datetime
import hashlib

router = APIRouter()

# 筛选配置存储文件路径
FILTER_PRESETS_FILE = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'filter_presets.json')
AUTO_FILTERS_FILE = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'auto_filters.json')
MAX_AUTO_FILTERS = 5000  # 自动保存的 filter 最大数量


class FilterPreset(BaseModel):
    """筛选配置模型"""
    id: str
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]
    created_at: str
    last_used: Optional[str] = None
    is_auto_save: bool = False  # 是否为自动保存


def _load_presets() -> Dict[str, FilterPreset]:
    """加载所有预设配置（用户手动保存的）"""
    if not os.path.exists(FILTER_PRESETS_FILE):
        return {}

    try:
        with open(FILTER_PRESETS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            presets = {}
            for k, v in data.items():
                # 排除自动保存的 filter
                if v.get('is_auto_save', False):
                    continue
                if 'name' not in v:
                    config = v.get('config', {})
                    v['name'] = config.get('name', '未命名预设')
                    v['description'] = config.get('description')
                presets[k] = FilterPreset(**v)
            return presets
    except Exception as e:
        print(f"Error loading presets: {e}")
        return {}


def _save_presets(presets: Dict[str, FilterPreset]):
    """保存所有预设配置（用户手动保存的）"""
    os.makedirs(os.path.dirname(FILTER_PRESETS_FILE), exist_ok=True)

    with open(FILTER_PRESETS_FILE, 'w', encoding='utf-8') as f:
        data = {k: v.model_dump() for k, v in presets.items()}
        json.dump(data, f, ensure_ascii=False, indent=2)


def _load_auto_filters() -> Dict[str, FilterPreset]:
    """加载自动保存的 filter 配置"""
    if not os.path.exists(AUTO_FILTERS_FILE):
        return {}

    try:
        with open(AUTO_FILTERS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            filters = {}
            for k, v in data.items():
                filters[k] = FilterPreset(**v)
            return filters
    except Exception as e:
        print(f"Error loading auto filters: {e}")
        return {}


def _save_auto_filters(filters: Dict[str, FilterPreset]):
    """保存自动保存的 filter 配置"""
    os.makedirs(os.path.dirname(AUTO_FILTERS_FILE), exist_ok=True)

    with open(AUTO_FILTERS_FILE, 'w', encoding='utf-8') as f:
        data = {k: v.model_dump() for k, v in filters.items()}
        json.dump(data, f, ensure_ascii=False, indent=2)


def _cleanup_old_auto_filters(filters: Dict[str, FilterPreset]):
    """清理超过最大数量的自动保存 filter，保留最新的"""
    if len(filters) <= MAX_AUTO_FILTERS:
        return filters

    # 按创建时间排序，删除最早的
    sorted_filters = sorted(
        filters.values(),
        key=lambda p: p.created_at,
        reverse=True
    )

    # 保留最新的 MAX_AUTO_FILTERS 个
    keep_ids = {f.id for f in sorted_filters[:MAX_AUTO_FILTERS]}
    filters = {k: v for k, v in filters.items() if k in keep_ids}
    return filters


def _generate_preset_id(config: Dict[str, Any]) -> str:
    """根据配置内容生成唯一ID"""
    config_str = json.dumps(config, sort_keys=True, ensure_ascii=False)
    hash_obj = hashlib.md5(config_str.encode('utf-8'))
    return hash_obj.hexdigest()[:8]


@router.post("/save-preset")
def save_filter_preset(config: Dict[str, Any]):
    """
    保存筛选配置（用户手动保存的预设）

    请求体示例:
    {
        "name": "我的预设",
        "description": "预设描述",
        "filterConfig": {...},
        "groupConfig": {...},
        "trendGranularity": "day",
        "trendLevel": "order",
        "distributionLevel": "context",
        "distributionField": "问题定位"
    }
    """
    is_auto_save = config.get('is_auto_save', False)
    name = config.get('name')
    description = config.get('description')

    # 构建用于生成ID的config（不包含name/description/is_auto_save）
    id_config = {
        'filterConfig': config.get('filterConfig'),
        'groupConfig': config.get('groupConfig'),
        'trendGranularity': config.get('trendGranularity'),
        'trendLevel': config.get('trendLevel'),
        'distributionLevel': config.get('distributionLevel'),
        'distributionField': config.get('distributionField')
    }

    preset_id = _generate_preset_id(id_config)

    if is_auto_save:
        # 自动保存的 filter
        filters = _load_auto_filters()

        if preset_id in filters:
            # 更新最后使用时间
            filters[preset_id].last_used = datetime.now().isoformat()
        else:
            # 创建新配置
            filters[preset_id] = FilterPreset(
                id=preset_id,
                name='自动保存',
                description=None,
                config=config,
                created_at=datetime.now().isoformat(),
                last_used=datetime.now().isoformat(),
                is_auto_save=True
            )
            # 清理旧数据
            filters = _cleanup_old_auto_filters(filters)

        _save_auto_filters(filters)
    else:
        # 用户手动保存的预设
        presets = _load_presets()

        if preset_id in presets:
            # 如果前端传了新的name/description，则更新
            if name:
                presets[preset_id].name = name
            if description is not None:
                presets[preset_id].description = description
            presets[preset_id].last_used = datetime.now().isoformat()
        else:
            # 创建新配置
            presets[preset_id] = FilterPreset(
                id=preset_id,
                name=name if name else '未命名预设',
                description=description,
                config=config,
                created_at=datetime.now().isoformat(),
                last_used=datetime.now().isoformat(),
                is_auto_save=False
            )

        _save_presets(presets)

    return {
        'id': preset_id,
        'name': name if name else ('自动保存' if is_auto_save else '未命名预设'),
        'description': description,
        'message': '筛选配置已保存'
    }


@router.get("/load-preset/{preset_id}")
def load_filter_preset(preset_id: str):
    """
    根据ID加载筛选配置（支持自动保存的 filter 和用户预设）
    """
    # 先尝试从用户预设中加载
    presets = _load_presets()
    if preset_id in presets:
        preset = presets[preset_id]
        preset.last_used = datetime.now().isoformat()
        _save_presets(presets)
        return {
            'id': preset.id,
            'name': preset.name,
            'description': preset.description,
            'config': preset.config,
            'created_at': preset.created_at,
            'last_used': preset.last_used
        }

    # 再尝试从自动保存的 filter 中加载
    filters = _load_auto_filters()
    if preset_id in filters:
        preset = filters[preset_id]
        preset.last_used = datetime.now().isoformat()
        _save_auto_filters(filters)
        return {
            'id': preset.id,
            'name': preset.name,
            'description': preset.description,
            'config': preset.config,
            'created_at': preset.created_at,
            'last_used': preset.last_used
        }

    raise HTTPException(status_code=404, detail=f"筛选配置不存在: {preset_id}")


@router.get("/presets")
def list_filter_presets(limit: int = 50):
    """
    列出用户手动保存的筛选预设（不包含自动保存的 filter）
    """
    presets = _load_presets()

    # 按最后使用时间排序
    sorted_presets = sorted(
        presets.values(),
        key=lambda p: p.last_used or p.created_at,
        reverse=True
    )

    return {
        'presets': [
            {
                'id': p.id,
                'name': p.name,
                'description': p.description,
                'config': p.config,
                'created_at': p.created_at,
                'last_used': p.last_used
            }
            for p in sorted_presets[:limit]
        ],
        'total': len(sorted_presets)
    }


@router.put("/preset/{preset_id}")
def update_filter_preset(preset_id: str, data: Dict[str, Any]):
    """
    更新筛选配置（只更新名称和描述）
    """
    presets = _load_presets()

    if preset_id not in presets:
        raise HTTPException(status_code=404, detail=f"预设不存在: {preset_id}")

    # 只更新 name 和 description
    if 'name' in data:
        presets[preset_id].name = data['name']
    if 'description' in data:
        presets[preset_id].description = data['description']

    _save_presets(presets)

    return {
        'message': '预设已更新',
        'id': preset_id,
        'name': presets[preset_id].name,
        'description': presets[preset_id].description
    }


@router.delete("/preset/{preset_id}")
def delete_filter_preset(preset_id: str):
    """
    删除筛选配置（只删除用户预设，不删除自动保存的 filter）
    """
    presets = _load_presets()

    if preset_id not in presets:
        raise HTTPException(status_code=404, detail=f"预设不存在: {preset_id}")

    del presets[preset_id]
    _save_presets(presets)

    return {
        'message': '预设已删除',
        'id': preset_id
    }
