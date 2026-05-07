from fastapi import APIRouter, UploadFile, File, Query, HTTPException, Body
from typing import Optional, List
import os
import shutil

from app.core.config import settings
from app.schemas import (
    OrderRecordResponse,
    PaginatedResponse,
    StatisticsResponse,
    UploadResponse,
    AdvancedFilterRequest,
    MultiLevelGroupRequest,
    FieldStatisticsResponse,
    FieldStatistics,
)
from app.schemas.filter_preset import (
    FilterPresetCreate,
    FilterPresetResponse,
    FilterPresetList,
)
from app.utils import parse_jsonl_file, process_records, storage
from app.utils.file_metadata import file_metadata_manager
from app.utils.filter_preset_manager import filter_preset_manager
from app.utils.advanced_filter import (
    FilterCondition,
    AdvancedFilter,
    GroupConfig,
    MultiLevelGrouper,
)

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
async def upload_jsonl_file(file: UploadFile = File(...)):
    """Upload and parse JSONL file"""
    # 验证文件扩展名 - 支持 .jsonl 和 .jsonl.1211 等格式
    if not (file.filename.endswith('.jsonl') or '.jsonl.' in file.filename):
        raise HTTPException(status_code=400, detail="Only JSONL files are allowed")

    # 保存上传的文件
    file_path = os.path.join(settings.UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        # 解析JSONL文件
        records = parse_jsonl_file(file_path)

        # 处理记录
        processed_records = process_records(records, file.filename)

        # 保存到存储
        imported_count = storage.add_records(processed_records)

        # 记录文件元数据
        file_size = os.path.getsize(file_path)
        file_metadata_manager.add_file_metadata(file.filename, file_size, imported_count)

        return UploadResponse(
            filename=file.filename,
            records_count=imported_count,
            message=f"Successfully imported {imported_count} records"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")


@router.get("/records", response_model=PaginatedResponse)
def get_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1),
    is_badcase: Optional[bool] = Query(None),
    问题定位: Optional[str] = Query(None),
    model_id: Optional[str] = Query(None),
    问题类型: Optional[str] = Query(None),
    stage: Optional[str] = Query(None),
    product: Optional[str] = Query(None),
    anno_by: Optional[str] = Query(None),
    is_es_order: Optional[bool] = Query(None),
    order_date: Optional[str] = Query(None),
    order_date_start: Optional[str] = Query(None),
    order_date_end: Optional[str] = Query(None),
    anno_date: Optional[str] = Query(None),
    anno_date_start: Optional[str] = Query(None),
    anno_date_end: Optional[str] = Query(None),
    ab_test_baseline: Optional[str] = Query(None),
    upload_filename: Optional[str] = Query(None),
    sort_by: str = Query("id"),
    sort_order: str = Query("desc"),
    search: Optional[str] = Query(None),
    msg_idx: Optional[str] = Query(None),
    ab_test_es_reply: Optional[str] = Query(None),
    ab_test_reward: Optional[str] = Query(None),
    备注: Optional[str] = Query(None),
):
    """Get paginated records with filtering and sorting"""
    # 限制 page_size 最大为 500
    page_size = min(page_size, 500)
    # 构建筛选条件
    filters = {}
    if is_badcase is not None:
        filters['is_badcase'] = is_badcase
    if 问题定位 is not None:
        filters['问题定位'] = 问题定位
    if model_id is not None:
        filters['model_id'] = model_id
    if stage is not None:
        filters['stage'] = stage
    if product is not None:
        filters['product'] = product
    if anno_by is not None:
        filters['anno_by'] = anno_by
    if is_es_order is not None:
        filters['is_es_order'] = is_es_order
    if order_date is not None:
        filters['order_date'] = order_date
    if order_date_start is not None:
        filters['order_date_start'] = order_date_start
    if order_date_end is not None:
        filters['order_date_end'] = order_date_end
    if anno_date is not None:
        filters['anno_date'] = anno_date
    if anno_date_start is not None:
        filters['anno_date_start'] = anno_date_start
    if anno_date_end is not None:
        filters['anno_date_end'] = anno_date_end
    if ab_test_baseline is not None:
        filters['ab_test_baseline'] = ab_test_baseline
    if upload_filename is not None:
        filters['upload_filename'] = upload_filename
    if search is not None:
        filters['search'] = search
    if msg_idx is not None:
        filters['msg_idx'] = msg_idx
    if ab_test_es_reply is not None:
        filters['ab_test_es_reply'] = ab_test_es_reply
    if ab_test_reward is not None:
        filters['ab_test_reward'] = ab_test_reward
    if 备注 is not None:
        filters['备注'] = 备注

    # 获取记录
    result = storage.get_records(
        filters=filters,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order
    )

    return PaginatedResponse(
        total=result['total'],
        page=result['page'],
        page_size=result['page_size'],
        data=[OrderRecordResponse(**r) for r in result['data']]
    )


@router.get("/statistics", response_model=StatisticsResponse)
def get_statistics(upload_filename: Optional[str] = Query(None)):
    """Get statistics and distributions"""
    stats = storage.get_statistics(upload_filename)
    return StatisticsResponse(**stats)


@router.post("/statistics-advanced", response_model=StatisticsResponse)
def get_statistics_advanced(filter_request: AdvancedFilterRequest):
    """Get statistics with advanced filter conditions"""
    # Load all records
    all_records = storage.load_records()

    # Apply file filter if specified
    if filter_request.upload_filename:
        all_records = [r for r in all_records if r.get('upload_filename') == filter_request.upload_filename]

    # 构建FilterCondition对象列表
    conditions = [
        FilterCondition(
            field=cond.field,
            operator=cond.operator,
            value=cond.value
        )
        for cond in filter_request.conditions
    ]

    # 创建AdvancedFilter并应用筛选
    advanced_filter = AdvancedFilter(conditions=conditions, logic=filter_request.logic)
    filtered_records = advanced_filter.filter_records(all_records)

    # Get IDs of filtered records
    filtered_ids = [record['id'] for record in filtered_records]

    # Calculate statistics based on filtered IDs
    stats = storage.get_statistics_by_ids(filtered_ids)
    return StatisticsResponse(**stats)


@router.get("/uploads")
def get_uploaded_files():
    """Get list of uploaded files with metadata"""
    # 获取所有文件元数据
    all_metadata = file_metadata_manager.get_all_metadata()

    # 从storage获取每个文件的实时记录数
    result_files = []
    for meta in all_metadata:
        filename = meta['filename']
        # 查询该文件的记录数
        file_records = storage.get_records(
            filters={'upload_filename': filename},
            page=1,
            page_size=1,
            sort_by='id',
            sort_order='desc'
        )
        count = file_records['total']

        # 更新元数据中的记录数（如果不一致）
        if count != meta.get('records_count', 0):
            file_metadata_manager.update_records_count(filename, count)
            meta['records_count'] = count

        # 添加count字段用于前端显示
        file_info = meta.copy()
        file_info['count'] = count
        result_files.append(file_info)

    # 按上传时间倒序排序
    result_files.sort(key=lambda x: x.get('upload_time', ''), reverse=True)

    return {"files": result_files}


@router.delete("/records")
def delete_records(upload_filename: Optional[str] = Query(None)):
    """Delete records by upload filename"""
    if not upload_filename:
        raise HTTPException(status_code=400, detail="upload_filename is required")

    deleted_count = storage.delete_records_by_filename(upload_filename)

    # 删除文件元数据
    file_metadata_manager.delete_file_metadata(upload_filename)

    return {"message": f"Deleted {deleted_count} records", "deleted_count": deleted_count}


@router.post("/import-file", response_model=UploadResponse)
def import_file(filename: str = Query(..., description="文件名（位于uploads目录）")):
    """导入手动添加到uploads目录的文件

    用于导入直接复制到uploads目录的JSONL文件，
    会解析文件并添加到系统中。
    """
    # 构建文件路径
    file_path = os.path.join(settings.UPLOAD_DIR, filename)

    # 检查文件是否存在
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=404,
            detail=f"文件 '{filename}' 不存在于uploads目录中"
        )

    # 验证文件扩展名
    if not (filename.endswith('.jsonl') or '.jsonl.' in filename):
        raise HTTPException(
            status_code=400,
            detail="只支持JSONL文件（.jsonl或.jsonl.*）"
        )

    # 检查文件是否已经被导入
    existing_metadata = file_metadata_manager.get_file_metadata(filename)
    if existing_metadata:
        raise HTTPException(
            status_code=400,
            detail=f"文件 '{filename}' 已经被导入，如需重新导入请先删除"
        )

    try:
        # 解析JSONL文件
        records = parse_jsonl_file(file_path)

        # 处理记录
        processed_records = process_records(records, filename)

        # 保存到存储
        imported_count = storage.add_records(processed_records)

        # 记录文件元数据
        file_size = os.path.getsize(file_path)
        file_metadata_manager.add_file_metadata(filename, file_size, imported_count)

        return UploadResponse(
            filename=filename,
            records_count=imported_count,
            message=f"成功导入 {imported_count} 条记录"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"处理文件时出错: {str(e)}"
        )


@router.get("/source-file-info")
def get_source_file_info():
    """获取源文件信息

    返回order_check_results.jsonl文件的详细信息，包括：
    - 文件路径、大小、修改时间
    - MD5哈希值
    - 记录数量
    """
    info = storage.get_source_file_info()
    return info


@router.post("/sync-source")
def sync_source_file():
    """同步源文件

    检查源文件是否发生变化，如果变化则重新加载数据。
    每次前端刷新时调用此接口来更新数据。
    """
    from datetime import datetime

    # 检查源文件是否变化
    changed, source_path, new_hash = storage.check_source_file_changed()

    if changed:
        # 重新加载数据
        record_count = storage.reload_from_source()
        return {
            "status": "reloaded",
            "message": f"源文件已更新，重新加载了 {record_count} 条记录",
            "source_file": source_path,
            "file_hash": new_hash,
            "record_count": record_count
        }
    else:
        # 文件未变化
        info = storage.get_source_file_info()
        return {
            "status": "unchanged",
            "message": "源文件未变化",
            "source_file": source_path,
            "file_hash": new_hash,
            "record_count": info.get("record_count", 0),
            "last_modified": info.get("modified")
        }


@router.get("/export")
def export_data():
    """导出数据

    返回当前所有数据的JSON格式，可以直接下载。
    """
    from fastapi.responses import Response

    export_data = storage.get_export_data()

    return Response(
        content=export_data,
        media_type="application/json",
        headers={
            "Content-Disposition": "attachment; filename=order_check_results_export.json"
        }
    )


@router.post("/sync-uploads")
def sync_uploads():
    """同步uploads目录（兼容旧接口）

    现在数据直接从order_check_results.jsonl读取，
    此接口主要用于向后兼容。
    调用storage.check_source_file_changed()来检查源文件变化。
    """
    from datetime import datetime

    # 检查源文件是否变化
    changed, source_path, new_hash = storage.check_source_file_changed()

    auto_import_details = []

    if changed:
        # 重新加载数据
        record_count = storage.reload_from_source()
        auto_import_details.append({
            "action": "reloaded",
            "source": source_path,
            "file_hash": new_hash,
            "message": f"检测到源文件变化，重新加载了 {record_count} 条记录"
        })
    else:
        auto_import_details.append({
            "action": "unchanged",
            "source": source_path,
            "file_hash": new_hash,
            "message": "源文件未变化"
        })

    # 为了兼容旧的前端，返回uploads目录的文件列表
    all_files = os.listdir(settings.UPLOAD_DIR)
    jsonl_files = [f for f in all_files if f.endswith('.jsonl') or '.jsonl.' in f]

    return {
        "message": f"同步完成: {auto_import_details[0].get('message', '')}",
        "total_files": len(jsonl_files),
        "imported_files": 0,
        "skipped_files": len(jsonl_files),
        "failed_files": 0,
        "auto_import": auto_import_details,
        "source_file_info": storage.get_source_file_info()
    }


@router.get("/grouped")
def get_grouped_records(
    group_by: str = Query(..., description="Field to group by"),
    page: int = Query(1, description="Page number for groups"),
    page_size: int = Query(10, description="Number of groups per page"),
    records_per_group: int = Query(50, description="Max records to show per group"),
    is_badcase: Optional[bool] = Query(None),
    问题定位: Optional[str] = Query(None),
    model_id: Optional[str] = Query(None),
    问题类型: Optional[str] = Query(None),
    stage: Optional[str] = Query(None),
    product: Optional[str] = Query(None),
    anno_by: Optional[str] = Query(None),
    is_es_order: Optional[bool] = Query(None),
    order_date: Optional[str] = Query(None),
    order_date_start: Optional[str] = Query(None),
    order_date_end: Optional[str] = Query(None),
    anno_date: Optional[str] = Query(None),
    anno_date_start: Optional[str] = Query(None),
    anno_date_end: Optional[str] = Query(None),
    ab_test_baseline: Optional[str] = Query(None),
    upload_filename: Optional[str] = Query(None),
    sort_by: str = Query("id"),
    sort_order: str = Query("desc"),
    search: Optional[str] = Query(None),
    msg_idx: Optional[str] = Query(None),
    ab_test_es_reply: Optional[str] = Query(None),
    ab_test_reward: Optional[str] = Query(None),
    备注: Optional[str] = Query(None),
):
    """Get grouped records with pagination"""
    # 构建筛选条件
    filters = {}
    if is_badcase is not None:
        filters['is_badcase'] = is_badcase
    if 问题定位 is not None:
        filters['问题定位'] = 问题定位
    if model_id is not None:
        filters['model_id'] = model_id
    if stage is not None:
        filters['stage'] = stage
    if product is not None:
        filters['product'] = product
    if anno_by is not None:
        filters['anno_by'] = anno_by
    if is_es_order is not None:
        filters['is_es_order'] = is_es_order
    if order_date is not None:
        filters['order_date'] = order_date
    if order_date_start is not None:
        filters['order_date_start'] = order_date_start
    if order_date_end is not None:
        filters['order_date_end'] = order_date_end
    if anno_date is not None:
        filters['anno_date'] = anno_date
    if anno_date_start is not None:
        filters['anno_date_start'] = anno_date_start
    if anno_date_end is not None:
        filters['anno_date_end'] = anno_date_end
    if ab_test_baseline is not None:
        filters['ab_test_baseline'] = ab_test_baseline
    if upload_filename is not None:
        filters['upload_filename'] = upload_filename
    if search is not None:
        filters['search'] = search
    if msg_idx is not None:
        filters['msg_idx'] = msg_idx
    if ab_test_es_reply is not None:
        filters['ab_test_es_reply'] = ab_test_es_reply
    if ab_test_reward is not None:
        filters['ab_test_reward'] = ab_test_reward
    if 备注 is not None:
        filters['备注'] = 备注

    result = storage.get_grouped_records(
        group_by=group_by,
        filters=filters,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        records_per_group=records_per_group
    )

    return result


@router.post("/advanced-filter")
def advanced_filter_records(request: AdvancedFilterRequest = Body(...)):
    """Advanced filtering with multiple conditions and AND/OR logic

    支持两种模式:
    1. 直接提供筛选条件 (conditions + logic)
    2. 通过preset_id加载保存的预设条件
    """
    # 限制 page_size 最大为 500
    page_size = min(request.page_size, 500)

    # 如果提供了preset_id，从预设加载筛选条件
    if request.preset_id:
        preset = filter_preset_manager.get_preset(request.preset_id)
        if not preset:
            raise HTTPException(status_code=404, detail=f"预设ID '{request.preset_id}' 不存在")

        # 使用预设中的筛选条件和逻辑
        conditions_data = preset['conditions']
        logic = preset['logic']
    else:
        # 使用请求中提供的筛选条件
        conditions_data = [
            {'field': cond.field, 'operator': cond.operator, 'value': cond.value}
            for cond in request.conditions
        ]
        logic = request.logic

    # Load all records
    all_records = storage.load_records()

    # Apply file filter if specified
    if request.upload_filename:
        all_records = [r for r in all_records if r.get('upload_filename') == request.upload_filename]

    # 构建FilterCondition对象列表
    conditions = [
        FilterCondition(
            field=cond['field'],
            operator=cond['operator'],
            value=cond['value']
        )
        for cond in conditions_data
    ]

    # 创建AdvancedFilter并应用筛选
    advanced_filter = AdvancedFilter(conditions=conditions, logic=logic)
    filtered_records = advanced_filter.filter_records(all_records)

    # 排序
    reverse = (request.sort_order == 'desc')
    filtered_records.sort(key=lambda x: x.get(request.sort_by, 0), reverse=reverse)

    # Pagination
    total = len(filtered_records)
    start = (request.page - 1) * page_size
    end = start + page_size
    paginated_records = filtered_records[start:end]

    response_data = {
        'total': total,
        'page': request.page,
        'page_size': page_size,
        'data': paginated_records,
        'filter_logic': logic,
        'conditions_count': len(conditions)
    }

    # 如果使用了预设，添加预设信息
    if request.preset_id:
        response_data['preset_id'] = request.preset_id
        response_data['preset_name'] = preset.get('name', '')

    return response_data


@router.post("/multi-level-group")
def multi_level_group_records(request: MultiLevelGroupRequest = Body(...)):
    """Multi-level grouping with pagination support"""
    # 限制 page_size 最大为 500
    page_size = min(request.page_size, 500)

    # Load all records
    all_records = storage.load_records()

    # Apply file filter if specified
    if request.upload_filename:
        all_records = [r for r in all_records if r.get('upload_filename') == request.upload_filename]

    # 如果有筛选条件，先应用筛选
    if request.filters and request.filters.conditions:
        conditions = [
            FilterCondition(
                field=cond.field,
                operator=cond.operator,
                value=cond.value
            )
            for cond in request.filters.conditions
        ]
        advanced_filter = AdvancedFilter(conditions=conditions, logic=request.filters.logic)
        all_records = advanced_filter.filter_records(all_records)

    # 构建GroupConfig对象列表
    group_configs = [
        GroupConfig(field=gc.field, order=gc.order)
        for gc in request.group_configs
    ]

    # 创建MultiLevelGrouper并应用分组
    grouper = MultiLevelGrouper(group_configs=group_configs)
    result = grouper.group_records(
        records=all_records,
        page=request.page,
        page_size=page_size
    )

    return result


@router.get("/field-stats", response_model=FieldStatisticsResponse)
def get_field_statistics():
    """Get field statistics to determine input method (input box vs dropdown)"""
    stats = storage.get_field_statistics()

    # 转换为FieldStatistics对象
    field_stats = {
        field: FieldStatistics(**stat_data)
        for field, stat_data in stats.items()
    }

    return FieldStatisticsResponse(statistics=field_stats)


# ==================== 筛选条件预设管理 ====================

@router.post("/filter-presets", response_model=FilterPresetResponse)
def create_filter_preset(preset: FilterPresetCreate = Body(...)):
    """创建筛选条件预设"""
    try:
        saved_preset = filter_preset_manager.save_preset(
            name=preset.name,
            conditions=preset.conditions,
            logic=preset.logic,
            description=preset.description
        )
        return FilterPresetResponse(**saved_preset)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建预设失败: {str(e)}")


@router.get("/filter-presets", response_model=FilterPresetList)
def list_filter_presets(
    limit: int = Query(100, ge=1, le=500, description="返回数量限制"),
    sort_by: str = Query("last_used", description="排序方式: last_used, created_at, use_count, name")
):
    """获取所有筛选条件预设列表"""
    try:
        presets = filter_preset_manager.list_presets(limit=limit, sort_by=sort_by)
        return FilterPresetList(
            presets=[FilterPresetResponse(**p) for p in presets],
            total=len(presets)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取预设列表失败: {str(e)}")


@router.get("/filter-presets/{preset_id}", response_model=FilterPresetResponse)
def get_filter_preset(preset_id: str):
    """获取Single filter condition预设"""
    preset = filter_preset_manager.get_preset(preset_id)
    if not preset:
        raise HTTPException(status_code=404, detail=f"预设ID '{preset_id}' 不存在")
    return FilterPresetResponse(**preset)


@router.put("/filter-presets/{preset_id}", response_model=FilterPresetResponse)
def update_filter_preset(
    preset_id: str,
    name: Optional[str] = Body(None),
    description: Optional[str] = Body(None),
    conditions: Optional[List[dict]] = Body(None),
    logic: Optional[str] = Body(None)
):
    """更新筛选条件预设"""
    updated_preset = filter_preset_manager.update_preset(
        preset_id=preset_id,
        name=name,
        description=description,
        conditions=conditions,
        logic=logic
    )
    if not updated_preset:
        raise HTTPException(status_code=404, detail=f"预设ID '{preset_id}' 不存在")
    return FilterPresetResponse(**updated_preset)


@router.delete("/filter-presets/{preset_id}")
def delete_filter_preset(preset_id: str):
    """删除筛选条件预设"""
    success = filter_preset_manager.delete_preset(preset_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"预设ID '{preset_id}' 不存在")
    return {"message": f"预设 '{preset_id}' 已删除", "success": True}

