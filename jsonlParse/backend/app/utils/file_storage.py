import json
import os
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from app.core.config import settings


class FileStorage:
    """直接从JSONL文件读取数据的管理类"""

    # 固定的源文件路径
    SOURCE_FILE_PATH = "/data/public/tmp_data/order_check_results.jsonl"

    def __init__(self):
        self.data_file = os.path.join(settings.DATA_DIR, "records.json")
        self.records_cache = None  # 数据缓存
        self.last_modified = None  # 文件修改时间缓存
        self._ensure_data_file()

    def _ensure_data_file(self):
        """确保数据文件存在"""
        if not os.path.exists(self.data_file):
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump({
                    "source_file": self.SOURCE_FILE_PATH,
                    "last_checked": None,
                    "last_modified": None,
                    "records": []
                }, f, ensure_ascii=False, indent=2)

    def _parse_jsonl_file(self, file_path: str) -> List[Dict[str, Any]]:
        """解析JSONL文件"""
        records = []
        with open(file_path, 'r', encoding='utf-8') as f:
            for line_number, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    # Extract fields from nested structure
                    if "fields" in data:
                        record = data["fields"]
                    else:
                        record = data
                    records.append(record)
                except json.JSONDecodeError as e:
                    print(f"Error parsing line {line_number}: {e}")
                    continue
        return records

    def _convert_str_to_bool(self, value: Any) -> bool:
        """Convert string boolean to actual boolean"""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() == "true"
        return False

    def _process_record(self, record: Dict[str, Any], upload_filename: str) -> Dict[str, Any]:
        """处理单条记录"""
        # Convert string booleans to actual booleans
        is_badcase = self._convert_str_to_bool(record.get("is_badcase", False))
        is_es_order = self._convert_str_to_bool(record.get("is_es_order", False))

        # 创建处理后的记录
        processed_record = {
            "order_id": record.get("order_id", ""),
            "is_badcase": is_badcase,
            "问题定位": record.get("问题定位", ""),
            "model_id": record.get("model_id", ""),
            "问题类型": record.get("问题类型", []),
            "stage": record.get("stage", ""),
            "备注": record.get("备注", ""),
            "product": record.get("product", ""),
            "msg_idx": record.get("msg_idx"),
            "anno_by": record.get("anno_by", ""),
            "is_es_order": is_es_order,
            "order_date": record.get("order_date", ""),
            "anno_date": record.get("anno_date", ""),
            "ab_test_baseline": record.get("ab_test_baseline", ""),
            "ab_test_es_reply": record.get("ab_test_es_reply", ""),
            "ab_test_reward": record.get("ab_test_reward", ""),
            "候选集链接": record.get("候选集链接"),
            "LS链接": record.get("LS链接"),
            "upload_filename": upload_filename,
        }
        return processed_record

    def check_source_file_changed(self) -> Tuple[bool, str, Optional[str]]:
        """检查源文件是否发生变化

        Returns:
            (是否变化, 文件路径, 文件哈希)
        """
        if not os.path.exists(self.SOURCE_FILE_PATH):
            return False, self.SOURCE_FILE_PATH, None

        # 计算文件哈希
        import hashlib
        md5_hash = hashlib.md5()
        with open(self.SOURCE_FILE_PATH, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                md5_hash.update(chunk)
        file_hash = md5_hash.hexdigest()

        # 加载当前记录的配置
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                raw_config = json.load(f)
            # 支持新旧格式：旧格式是数组，新格式是字典
            if isinstance(raw_config, list):
                config = {"file_hash": None}
            else:
                config = raw_config
        except:
            config = {"file_hash": None}

        # 比较哈希
        current_hash = config.get("file_hash")
        if current_hash != file_hash:
            return True, self.SOURCE_FILE_PATH, file_hash
        return False, self.SOURCE_FILE_PATH, current_hash

    def reload_from_source(self) -> int:
        """从源文件重新加载数据

        Returns:
            加载的记录数
        """
        if not os.path.exists(self.SOURCE_FILE_PATH):
            print(f"源文件不存在: {self.SOURCE_FILE_PATH}")
            return 0

        print(f"从源文件加载数据: {self.SOURCE_FILE_PATH}")

        # 计算文件哈希
        import hashlib
        md5_hash = hashlib.md5()
        with open(self.SOURCE_FILE_PATH, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                md5_hash.update(chunk)
        file_hash = md5_hash.hexdigest()

        # 解析并处理记录
        raw_records = self._parse_jsonl_file(self.SOURCE_FILE_PATH)

        # 为每条记录分配ID
        processed_records = []
        for i, record in enumerate(raw_records, 1):
            processed_record = self._process_record(record, "order_check_results.jsonl")
            processed_record['id'] = i
            processed_record['created_at'] = datetime.now().isoformat()
            processed_records.append(processed_record)

        # 保存到配置文件
        config = {
            "source_file": self.SOURCE_FILE_PATH,
            "last_checked": datetime.now().isoformat(),
            "last_modified": datetime.fromtimestamp(os.path.getmtime(self.SOURCE_FILE_PATH)).isoformat(),
            "file_hash": file_hash,
            "records": processed_records
        }

        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        # 更新缓存
        self.records_cache = processed_records
        self.last_modified = config["last_modified"]

        print(f"成功加载 {len(processed_records)} 条记录")
        return len(processed_records)

    def load_records(self) -> List[Dict[str, Any]]:
        """加载所有记录（带缓存）"""
        # 检查是否需要重新加载
        changed, _, new_hash = self.check_source_file_changed()

        if changed or self.records_cache is None:
            print("检测到源文件变化，重新加载数据...")
            self.reload_from_source()
        else:
            # 从配置文件加载
            try:
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                self.records_cache = config.get("records", [])
                self.last_modified = config.get("last_modified")
            except Exception as e:
                print(f"加载记录失败: {e}")
                self.records_cache = []

        return self.records_cache if self.records_cache else []

    def save_records(self, records: List[Dict[str, Any]]):
        """保存所有记录"""
        # 计算文件哈希
        file_hash = None
        if os.path.exists(self.SOURCE_FILE_PATH):
            import hashlib
            md5_hash = hashlib.md5()
            with open(self.SOURCE_FILE_PATH, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    md5_hash.update(chunk)
            file_hash = md5_hash.hexdigest()

        config = {
            "source_file": self.SOURCE_FILE_PATH,
            "last_checked": datetime.now().isoformat(),
            "last_modified": datetime.fromtimestamp(os.path.getmtime(self.SOURCE_FILE_PATH)).isoformat() if os.path.exists(self.SOURCE_FILE_PATH) else None,
            "file_hash": file_hash,
            "records": records
        }

        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        self.records_cache = records

    def add_records(self, new_records: List[Dict[str, Any]]):
        """添加新记录（此功能已弃用，直接从源文件读取）"""
        # 不再支持追加，所有数据都从源文件读取
        print("警告: add_records 已弃用，数据应从源文件 order_check_results.jsonl 读取")
        return 0

    def get_source_file_info(self) -> Dict[str, Any]:
        """获取源文件信息"""
        if not os.path.exists(self.SOURCE_FILE_PATH):
            return {
                "exists": False,
                "path": self.SOURCE_FILE_PATH,
                "size": 0,
                "modified": None,
                "hash": None,
                "record_count": 0
            }

        import hashlib
        file_hash = hashlib.md5()
        with open(self.SOURCE_FILE_PATH, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                file_hash.update(chunk)

        file_size = os.path.getsize(self.SOURCE_FILE_PATH)
        modified_time = os.path.getmtime(self.SOURCE_FILE_PATH)

        return {
            "exists": True,
            "path": self.SOURCE_FILE_PATH,
            "size": file_size,
            "size_formatted": self._format_size(file_size),
            "modified": datetime.fromtimestamp(modified_time).isoformat(),
            "hash": file_hash.hexdigest(),
            "record_count": len(self.load_records())
        }

    def _format_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

    def get_export_data(self) -> str:
        """获取导出数据（JSON格式）"""
        records = self.load_records()
        return json.dumps(records, ensure_ascii=False, indent=2)

    def get_records(self, filters: Dict[str, Any] = None,
                   page: int = 1, page_size: int = 50,
                   sort_by: str = 'id', sort_order: str = 'desc') -> Dict[str, Any]:
        """获取记录（支持筛选、Pagination、排序）"""
        records = self.load_records()

        # 应用筛选
        if filters:
            filtered_records = []
            for record in records:
                match = True
                for key, value in filters.items():
                    # None 表示不筛选该字段
                    if value is None:
                        continue

                    # 空字符串表示筛选字段is empty的记录
                    if value == '':
                        record_value = record.get(key, '')
                        if record_value not in [None, '', []]:
                            match = False
                            break
                        continue

                    # 日期范围筛选 - 订单日期
                    if key == 'order_date_start':
                        record_date = record.get('order_date', '')
                        if record_date and record_date < value:
                            match = False
                            break
                        continue
                    if key == 'order_date_end':
                        record_date = record.get('order_date', '')
                        if record_date and record_date > value:
                            match = False
                            break
                        continue

                    # 日期范围筛选 - 标注日期
                    if key == 'anno_date_start':
                        record_date = record.get('anno_date', '')
                        if record_date and record_date < value:
                            match = False
                            break
                        continue
                    if key == 'anno_date_end':
                        record_date = record.get('anno_date', '')
                        if record_date and record_date > value:
                            match = False
                            break
                        continue

                    # 布尔值筛选
                    if isinstance(value, bool):
                        if record.get(key) != value:
                            match = False
                            break
                    # 字符串筛选（contains匹配）
                    elif key == 'search':
                        search_match = False
                        for search_field in ['order_id', 'model_id', '备注']:
                            field_value = str(record.get(search_field, ''))
                            if value.lower() in field_value.lower():
                                search_match = True
                                break
                        if not search_match:
                            match = False
                            break
                    # 精确匹配
                    else:
                        if record.get(key) != value:
                            match = False
                            break

                if match:
                    filtered_records.append(record)
            records = filtered_records

        # 排序
        reverse = (sort_order == 'desc')
        records.sort(key=lambda x: x.get(sort_by, 0), reverse=reverse)

        # Pagination
        total = len(records)
        start = (page - 1) * page_size
        end = start + page_size
        paginated_records = records[start:end]

        return {
            'total': total,
            'page': page,
            'page_size': page_size,
            'data': paginated_records
        }

    def get_statistics(self, upload_filename: str = None) -> Dict[str, Any]:
        """获取统计信息"""
        records = self.load_records()

        # 如果指定了文件名，只统计该文件的记录
        if upload_filename:
            records = [r for r in records if r.get('upload_filename') == upload_filename]

        total_records = len(records)
        badcase_count = sum(1 for r in records if r.get('is_badcase') == True)

        # 计算订单级别统计
        from collections import Counter
        orders = {}  # {order_id: [records]}
        for r in records:
            order_id = r.get('order_id')
            if order_id:
                if order_id not in orders:
                    orders[order_id] = []
                orders[order_id].append(r)

        total_orders = len(orders)

        # 订单级Badcase：contains至少一个badcase记录的订单数
        order_level_badcase_count = sum(
            1 for order_records in orders.values()
            if any(r.get('is_badcase') == True for r in order_records)
        )

        # 计算各种分布
        问题定位_dist = Counter(r.get('问题定位') for r in records if r.get('问题定位'))
        stage_dist = Counter(r.get('stage') for r in records if r.get('stage'))
        model_id_dist = Counter(r.get('model_id') for r in records if r.get('model_id'))
        product_dist = Counter(r.get('product') for r in records if r.get('product'))
        anno_by_dist = Counter(r.get('anno_by') for r in records if r.get('anno_by'))
        date_dist = Counter(r.get('order_date') for r in records if r.get('order_date'))

        # 问题类型分布（数组字段）
        问题类型_list = []
        for r in records:
            if r.get('问题类型') and isinstance(r.get('问题类型'), list):
                问题类型_list.extend(r.get('问题类型'))
        问题类型_dist = Counter(问题类型_list)

        return {
            'total_records': total_records,
            'badcase_count': badcase_count,
            'badcase_rate': badcase_count / total_records if total_records > 0 else 0,
            'total_orders': total_orders,
            'order_level_badcase_count': order_level_badcase_count,
            'order_level_badcase_rate': order_level_badcase_count / total_orders if total_orders > 0 else 0,
            'context_badcase_count': badcase_count,
            'context_badcase_rate': badcase_count / total_records if total_records > 0 else 0,
            '问题定位_distribution': dict(问题定位_dist),
            '问题类型_distribution': dict(问题类型_dist),
            'stage_distribution': dict(stage_dist),
            'model_id_distribution': dict(model_id_dist),
            'product_distribution': dict(product_dist),
            'anno_by_distribution': dict(anno_by_dist),
            'date_distribution': dict(date_dist),
        }

    def get_statistics_by_ids(self, record_ids: List[int]) -> Dict[str, Any]:
        """根据记录ID列表获取统计信息"""
        records = self.load_records()
        
        # 创建ID集合以提高查找效率
        id_set = set(record_ids)
        
        # 过滤出指定ID的记录
        filtered_records = [r for r in records if r.get('id') in id_set]
        
        # 使用与get_statistics相同的逻辑计算统计
        total_records = len(filtered_records)
        badcase_count = sum(1 for r in filtered_records if r.get('is_badcase') == True)
        
        # 计算订单级别统计
        from collections import Counter
        orders = {}  # {order_id: [records]}
        for r in filtered_records:
            order_id = r.get('order_id')
            if order_id:
                if order_id not in orders:
                    orders[order_id] = []
                orders[order_id].append(r)
        
        total_orders = len(orders)
        
        # 订单级Badcase：contains至少一个badcase记录的订单数
        order_level_badcase_count = sum(
            1 for order_records in orders.values()
            if any(r.get('is_badcase') == True for r in order_records)
        )
        
        # 计算各种分布
        问题定位_dist = Counter(r.get('问题定位') for r in filtered_records if r.get('问题定位'))
        stage_dist = Counter(r.get('stage') for r in filtered_records if r.get('stage'))
        model_id_dist = Counter(r.get('model_id') for r in filtered_records if r.get('model_id'))
        product_dist = Counter(r.get('product') for r in filtered_records if r.get('product'))
        anno_by_dist = Counter(r.get('anno_by') for r in filtered_records if r.get('anno_by'))
        date_dist = Counter(r.get('order_date') for r in filtered_records if r.get('order_date'))
        
        # 问题类型分布（数组字段）
        问题类型_list = []
        for r in filtered_records:
            if r.get('问题类型') and isinstance(r.get('问题类型'), list):
                问题类型_list.extend(r.get('问题类型'))
        问题类型_dist = Counter(问题类型_list)
        
        return {
            'total_records': total_records,
            'badcase_count': badcase_count,
            'badcase_rate': badcase_count / total_records if total_records > 0 else 0,
            'total_orders': total_orders,
            'order_level_badcase_count': order_level_badcase_count,
            'order_level_badcase_rate': order_level_badcase_count / total_orders if total_orders > 0 else 0,
            'context_badcase_count': badcase_count,
            'context_badcase_rate': badcase_count / total_records if total_records > 0 else 0,
            '问题定位_distribution': dict(问题定位_dist),
            '问题类型_distribution': dict(问题类型_dist),
            'stage_distribution': dict(stage_dist),
            'model_id_distribution': dict(model_id_dist),
            'product_distribution': dict(product_dist),
            'anno_by_distribution': dict(anno_by_dist),
            'date_distribution': dict(date_dist),
        }


    def get_uploaded_files(self) -> List[str]:
        """获取已上传的文件列表"""
        records = self.load_records()
        filenames = set(r.get('upload_filename') for r in records if r.get('upload_filename'))
        return list(filenames)

    def delete_records_by_filename(self, filename: str) -> int:
        """根据文件名删除记录"""
        records = self.load_records()
        filtered_records = [r for r in records if r.get('upload_filename') != filename]
        deleted_count = len(records) - len(filtered_records)
        self.save_records(filtered_records)
        return deleted_count

    def get_grouped_records(self, group_by: str, filters: Dict[str, Any] = None,
                           sort_by: str = 'id', sort_order: str = 'desc',
                           page: int = 1, page_size: int = 10,
                           records_per_group: int = 50) -> Dict[str, Any]:
        """获取分组记录（支持Pagination）

        Args:
            group_by: 分组字段
            filters: 筛选条件
            sort_by: 排序字段
            sort_order: 排序方向
            page: 分组的页码（第几页的分组）
            page_size: 每页显示多少个分组
            records_per_group: 每个分组最多显示多少条记录
        """
        records = self.load_records()

        # 应用筛选
        if filters:
            filtered_records = []
            for record in records:
                match = True
                for key, value in filters.items():
                    # None 表示不筛选该字段
                    if value is None:
                        continue

                    # 空字符串表示筛选字段is empty的记录
                    if value == '':
                        record_value = record.get(key, '')
                        if record_value not in [None, '', []]:
                            match = False
                            break
                        continue

                    # 日期范围筛选 - 订单日期
                    if key == 'order_date_start':
                        record_date = record.get('order_date', '')
                        if record_date and record_date < value:
                            match = False
                            break
                        continue
                    if key == 'order_date_end':
                        record_date = record.get('order_date', '')
                        if record_date and record_date > value:
                            match = False
                            break
                        continue

                    # 日期范围筛选 - 标注日期
                    if key == 'anno_date_start':
                        record_date = record.get('anno_date', '')
                        if record_date and record_date < value:
                            match = False
                            break
                        continue
                    if key == 'anno_date_end':
                        record_date = record.get('anno_date', '')
                        if record_date and record_date > value:
                            match = False
                            break
                        continue

                    # 布尔值筛选
                    if isinstance(value, bool):
                        if record.get(key) != value:
                            match = False
                            break
                    # 字符串筛选（contains匹配）
                    elif key == 'search':
                        search_match = False
                        for search_field in ['order_id', 'model_id', '备注']:
                            field_value = str(record.get(search_field, ''))
                            if value.lower() in field_value.lower():
                                search_match = True
                                break
                        if not search_match:
                            match = False
                            break
                    # 精确匹配
                    else:
                        if record.get(key) != value:
                            match = False
                            break

                if match:
                    filtered_records.append(record)
            records = filtered_records

        # 按指定字段分组
        from collections import defaultdict
        grouped = defaultdict(list)

        for record in records:
            group_value = record.get(group_by, 'Unknown')
            # 处理空值
            if group_value is None or group_value == '':
                group_value = '(空)'
            grouped[group_value].append(record)

        # 排序每个分组内的记录
        reverse = (sort_order == 'desc')
        for group_value in grouped:
            grouped[group_value].sort(key=lambda x: x.get(sort_by, 0), reverse=reverse)

        # 转换为列表格式，contains分组信息（每个分组只取前N条记录）
        all_groups = []
        for group_value, group_records in sorted(grouped.items()):
            all_groups.append({
                'group_value': str(group_value),
                'count': len(group_records),
                'total_records': len(group_records),  # 该分组的总记录数
                'records': group_records[:records_per_group]  # 只返回前N条
            })

        # 对分组进行Pagination
        total_groups = len(all_groups)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_groups = all_groups[start_idx:end_idx]

        return {
            'group_by': group_by,
            'total_groups': total_groups,
            'total_records': len(records),
            'page': page,
            'page_size': page_size,
            'groups': paginated_groups
        }

    def get_field_statistics(self) -> Dict[str, Any]:
        """获取Field statistics，用于判断使用输入框还是选择器"""
        records = self.load_records()
        if not records:
            return {}

        stats = {}
        sample_record = records[0]

        for field in sample_record.keys():
            if field in ['id', 'created_at', 'updated_at', '候选集链接', 'LS链接']:
                continue

            unique_values = set()
            max_length = 0
            total_count = len(records)
            non_empty_count = 0
            has_empty = False  # 新增：标记是否有空值

            for record in records:
                value = record.get(field)
                if value is not None and value != '' and value != []:
                    non_empty_count += 1
                    if isinstance(value, list):
                        for item in value:
                            unique_values.add(str(item))
                            max_length = max(max_length, len(str(item)))
                    else:
                        unique_values.add(str(value))
                        max_length = max(max_length, len(str(value)))
                else:
                    has_empty = True  # 标记有空值

            unique_count = len(unique_values)

            # 决定使用什么输入方式
            # 规则：种类>30 或 平均长度>20 使用输入框，否则使用选择器
            use_input = unique_count > 30 or max_length > 20

            stats[field] = {
                'unique_count': unique_count,
                'max_length': max_length,
                'non_empty_rate': non_empty_count / total_count if total_count > 0 else 0,
                'has_empty': has_empty,  # 新增：是否有空值
                'use_input': use_input,
                'unique_values': list(unique_values)[:100] if not use_input else []  # 选择器模式返回所有唯一值（最多100个）
            }

        return stats


# 全局存储实例
storage = FileStorage()
