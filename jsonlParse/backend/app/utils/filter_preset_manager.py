import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any


class FilterPresetManager:
    """筛选条件预设管理类"""

    def __init__(self, data_dir: str = "./data"):
        self.data_file = Path(data_dir) / "filter_presets.json"
        self._ensure_file()

    def _ensure_file(self):
        """确保数据文件存在"""
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.data_file.exists():
            self._save_presets([])

    def _load_presets(self) -> List[Dict[str, Any]]:
        """加载所有预设"""
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading filter presets: {e}")
            return []

    def _save_presets(self, presets: List[Dict[str, Any]]):
        """保存预设到文件"""
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(presets, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error saving filter presets: {e}")
            raise

    def save_preset(
        self,
        name: str,
        conditions: List[dict],
        logic: str,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """保存筛选条件预设"""
        presets = self._load_presets()

        preset = {
            "id": str(uuid.uuid4())[:8],  # 8位唯一ID
            "name": name,
            "description": description,
            "conditions": conditions,
            "logic": logic,
            "created_at": datetime.now().isoformat(),
            "last_used": None,
            "use_count": 0
        }

        presets.append(preset)
        self._save_presets(presets)
        return preset

    def get_preset(self, preset_id: str) -> Optional[Dict[str, Any]]:
        """获取筛选条件预设并更新使用统计"""
        presets = self._load_presets()

        for i, preset in enumerate(presets):
            if preset["id"] == preset_id:
                # 更新使用统计
                preset["last_used"] = datetime.now().isoformat()
                preset["use_count"] = preset.get("use_count", 0) + 1
                presets[i] = preset
                self._save_presets(presets)
                return preset

        return None

    def list_presets(self, limit: int = 100, sort_by: str = "last_used") -> List[Dict[str, Any]]:
        """列出所有预设

        Args:
            limit: 返回数量限制
            sort_by: 排序方式，可选值: last_used, created_at, use_count, name
        """
        presets = self._load_presets()

        # 按指定字段排序
        if sort_by == "last_used":
            presets.sort(
                key=lambda x: x.get("last_used") or x["created_at"],
                reverse=True
            )
        elif sort_by == "created_at":
            presets.sort(key=lambda x: x["created_at"], reverse=True)
        elif sort_by == "use_count":
            presets.sort(key=lambda x: x.get("use_count", 0), reverse=True)
        elif sort_by == "name":
            presets.sort(key=lambda x: x["name"])

        return presets[:limit]

    def update_preset(
        self,
        preset_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        conditions: Optional[List[dict]] = None,
        logic: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """更新筛选条件预设"""
        presets = self._load_presets()

        for i, preset in enumerate(presets):
            if preset["id"] == preset_id:
                if name is not None:
                    preset["name"] = name
                if description is not None:
                    preset["description"] = description
                if conditions is not None:
                    preset["conditions"] = conditions
                if logic is not None:
                    preset["logic"] = logic

                presets[i] = preset
                self._save_presets(presets)
                return preset

        return None

    def delete_preset(self, preset_id: str) -> bool:
        """删除预设"""
        presets = self._load_presets()
        original_count = len(presets)

        presets = [p for p in presets if p["id"] != preset_id]

        if len(presets) < original_count:
            self._save_presets(presets)
            return True

        return False

    def search_presets(self, keyword: str) -> List[Dict[str, Any]]:
        """搜索预设（按名称或描述）"""
        presets = self._load_presets()
        keyword_lower = keyword.lower()

        results = []
        for preset in presets:
            if (keyword_lower in preset["name"].lower() or
                (preset.get("description") and keyword_lower in preset["description"].lower())):
                results.append(preset)

        return results


# 创建全局实例
filter_preset_manager = FilterPresetManager()
