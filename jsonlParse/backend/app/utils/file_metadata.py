import json
import os
import hashlib
from datetime import datetime
from typing import Optional, Dict, List
from app.core.config import settings


class FileMetadataManager:
    """文件元数据管理器"""

    def __init__(self, metadata_file: str = None):
        """初始化元数据管理器

        Args:
            metadata_file: 元数据文件路径，默认为 data/file_metadata.json
        """
        if metadata_file is None:
            metadata_file = os.path.join(settings.DATA_DIR, "file_metadata.json")
        self.metadata_file = metadata_file
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        """确保元数据文件存在"""
        if not os.path.exists(self.metadata_file):
            os.makedirs(os.path.dirname(self.metadata_file), exist_ok=True)
            self._save_metadata([])

    def _load_metadata(self) -> List[Dict]:
        """加载元数据"""
        try:
            with open(self.metadata_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _save_metadata(self, metadata: List[Dict]):
        """保存元数据"""
        with open(self.metadata_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

    def _format_size(self, size_bytes: int) -> str:
        """格式化文件大小

        Args:
            size_bytes: 字节数

        Returns:
            格式化后的大小字符串 (B, KB, MB, GB)
        """
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

    def _calculate_file_hash(self, file_path: str) -> Optional[str]:
        """计算文件MD5哈希

        Args:
            file_path: 文件路径

        Returns:
            MD5哈希值，如果文件不存在返回None
        """
        if not os.path.exists(file_path):
            return None

        md5_hash = hashlib.md5()
        with open(file_path, "rb") as f:
            # 分块读取，避免大文件占用过多内存
            for chunk in iter(lambda: f.read(4096), b""):
                md5_hash.update(chunk)
        return md5_hash.hexdigest()

    def _find_unique_display_name(self, display_name: str, current_filename: str = None) -> str:
        """查找唯一的显示名称

        如果display_name已存在，自动添加数字后缀

        Args:
            display_name: 期望的显示名称
            current_filename: 当前文件名（重命名时使用，排除自己）

        Returns:
            唯一的显示名称
        """
        metadata = self._load_metadata()
        existing_names = [
            meta['display_name']
            for meta in metadata
            if current_filename is None or meta['filename'] != current_filename
        ]

        if display_name not in existing_names:
            return display_name

        # 添加数字后缀
        base_name = display_name
        counter = 1
        while f"{base_name} ({counter})" in existing_names:
            counter += 1
        return f"{base_name} ({counter})"

    def add_file_metadata(self, filename: str, file_size: int, records_count: int) -> Dict:
        """添加或更新文件元数据

        Args:
            filename: 文件名
            file_size: 文件大小（字节）
            records_count: 记录数

        Returns:
            创建或更新的元数据对象
        """
        metadata = self._load_metadata()

        # 检查是否已存在
        existing_index = None
        for i, meta in enumerate(metadata):
            if meta['filename'] == filename:
                existing_index = i
                break

        # 构建文件路径
        file_path = os.path.join(settings.UPLOAD_DIR, filename)

        # 计算文件哈希
        file_hash = self._calculate_file_hash(file_path)

        # 获取文件修改时间
        last_modified = None
        if os.path.exists(file_path):
            last_modified = datetime.fromtimestamp(os.path.getmtime(file_path)).isoformat()

        # 创建或更新元数据
        if existing_index is not None:
            # 更新现有元数据
            meta = metadata[existing_index]
            meta['file_size'] = file_size
            meta['file_size_formatted'] = self._format_size(file_size)
            meta['records_count'] = records_count
            meta['file_hash'] = file_hash
            meta['last_modified'] = last_modified
            # 保持原有的 display_name 和 upload_time
        else:
            # 创建新元数据
            upload_time = datetime.now().isoformat()
            display_name = self._find_unique_display_name(filename)

            meta = {
                'filename': filename,
                'original_filename': filename,
                'display_name': display_name,
                'file_size': file_size,
                'file_size_formatted': self._format_size(file_size),
                'upload_time': upload_time,
                'records_count': records_count,
                'file_path': f"./uploads/{filename}",
                'file_hash': file_hash,
                'last_modified': last_modified
            }
            metadata.append(meta)

        self._save_metadata(metadata)
        return meta

    def get_file_metadata(self, filename: str) -> Optional[Dict]:
        """获取单个文件的元数据

        Args:
            filename: 文件名

        Returns:
            元数据对象，如果不存在返回None
        """
        metadata = self._load_metadata()
        for meta in metadata:
            if meta['filename'] == filename:
                return meta
        return None

    def get_all_metadata(self) -> List[Dict]:
        """获取所有文件的元数据

        Returns:
            元数据列表
        """
        return self._load_metadata()

    def update_display_name(self, filename: str, new_display_name: str) -> Optional[Dict]:
        """更新文件显示名称

        Args:
            filename: 文件名
            new_display_name: 新的显示名称

        Returns:
            更新后的元数据对象，如果文件不存在返回None
        """
        metadata = self._load_metadata()

        for meta in metadata:
            if meta['filename'] == filename:
                # 确保名称唯一
                unique_name = self._find_unique_display_name(new_display_name, filename)
                meta['display_name'] = unique_name
                self._save_metadata(metadata)
                return meta

        return None

    def delete_file_metadata(self, filename: str) -> bool:
        """删除文件元数据

        Args:
            filename: 文件名

        Returns:
            是否成功删除
        """
        metadata = self._load_metadata()
        original_length = len(metadata)
        metadata = [meta for meta in metadata if meta['filename'] != filename]

        if len(metadata) < original_length:
            self._save_metadata(metadata)
            return True
        return False

    def update_records_count(self, filename: str, records_count: int) -> Optional[Dict]:
        """更新文件的记录数

        Args:
            filename: 文件名
            records_count: 新的记录数

        Returns:
            更新后的元数据对象，如果文件不存在返回None
        """
        metadata = self._load_metadata()

        for meta in metadata:
            if meta['filename'] == filename:
                meta['records_count'] = records_count
                self._save_metadata(metadata)
                return meta

        return None

    def validate_files(self) -> List[Dict]:
        """验证所有文件是否存在

        为每个文件添加 status 字段：
        - 'ok': 文件存在
        - 'missing': 文件不存在

        Returns:
            带有status字段的元数据列表
        """
        metadata = self._load_metadata()

        for meta in metadata:
            file_path = os.path.join(settings.UPLOAD_DIR, meta['filename'])
            meta['status'] = 'ok' if os.path.exists(file_path) else 'missing'

        return metadata

    def file_hash_exists(self, file_hash: str) -> bool:
        """检查指定哈希值的文件是否已经导入

        Args:
            file_hash: MD5哈希值

        Returns:
            True if文件已存在，False otherwise
        """
        metadata = self._load_metadata()
        for meta in metadata:
            if meta.get('file_hash') == file_hash:
                return True
        return False

    def calculate_file_hash_external(self, file_path: str) -> Optional[str]:
        """公开的计算文件哈希的方法（用于外部调用）

        Args:
            file_path: 文件路径

        Returns:
            MD5哈希值，如果文件不存在返回None
        """
        return self._calculate_file_hash(file_path)


# 全局单例
file_metadata_manager = FileMetadataManager()
