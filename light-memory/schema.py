import logging
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

logger = logging.getLogger(__name__)


class MessageIn(BaseModel):
    """单条聊天消息。"""

    role: Literal["user", "assistant"] = Field(default="user", description="消息角色，仅允许 user 或 assistant")
    text: str = Field(..., description="消息文本内容")
    ts_ms: Optional[int] = Field(default=0, description="消息时间戳（毫秒），0 表示未指定")


class BaseMemoryRequest(BaseModel):
    """记忆相关请求的公共基类。"""

    log_id: Optional[str] = Field(default=None, description="log_id，联调使用，不传则服务端自动生成")
    user_id: str = Field(..., description="user_id")
    assistant_id: str = Field(..., description="bot_id，用于隔离不同 Bot 的聊天记忆")
    product: str = Field(..., description="产品标识，如 flip、accrush 等")
    group_id: Optional[str] = Field(default=None, description="group_id，用于隔离用户可能会与bot聊不同的话题的场景, 如果传了该字段，记忆隔离粒度为 user_id + assistant_id + group_id")
    user_name: Optional[str] = Field(default=None, description="用户昵称")
    bot_name: Optional[str] = Field(default=None, description="Bot 昵称")
    bot_prompt: Optional[str] = Field(default=None, description="产品侧传入的bot人设/背景提示，仅用于辅助记忆提取, 不写入向量库")
    msgs: List[MessageIn] = Field(default_factory=list, description="聊天消息列表, 按时间正序排列, 只需要传最近N句没有提取过记忆的msgs")


class MemoryRequest(BaseMemoryRequest):
    """记忆写入请求，在公共字段基础上支持自定义 prompt。"""

    fact_prompt: Optional[str] = Field(default=None, description="自定义 fact 提取 prompt，不传则使用服务端默认配置")
    update_prompt: Optional[str] = Field(default=None, description="自定义 update 判定 prompt，不传则使用服务端默认配置")


class MemoryRetrieveRequest(BaseMemoryRequest):
    """记忆检索请求。"""

    top_k: Optional[int] = Field(default=10, description="返回的最大记忆条数")
    retrieve_type: Optional[str] = Field(default="all", description="检索类型：fact（仅事实记忆）/ timeline（仅时间线）/ all（全部）")
    retrieve_range: Optional[str] = Field(default="session", description="检索范围：user（用户与所有 AI 的聊天）/ session（仅当前 user_id + assistant_id + group_id 会话）")
    query: Optional[str] = Field(default="", description="检索查询文本，默认可不传，不传则使用 msgs 中的内容作为检索依据")
    max_fact_extract_seq: Optional[int] = Field(default=None, description="fact 提取序列号上界（含），传入后只检索 seq ≤ 该值的 fact 记忆，用于模拟历史位置的记忆检索调试")
    max_extract_msg_cursor: Optional[int] = Field(default=None, description="消息游标上界（含），调试回放开启时按版本游标回放历史 fact 记忆（含 UPDATE/DELETE）")


class MemoryItem(BaseModel):
    """单条记忆结构，写入响应和检索响应共用。"""

    memory_id: Optional[str] = Field(default=None, description="memory_id")
    sender_id: Optional[str] = Field(default=None, description="发送者 ID，区分记忆来源")
    role: str = Field(default="user", description="角色标识：user 或 assistant")
    content: str = Field(..., description="记忆原文内容")
    memory_layer: Optional[str] = Field(default="", description="记忆层级")
    memory_type: Optional[str] = Field(default="", description="记忆类型，如 default / profile")
    formatted: Optional[str] = Field(default="", description="格式化后可直接塞入 prompt 的字符串")
    score: Optional[float] = Field(default=0.0, description="检索相似度分数，仅检索响应中有意义")
    ts_ms: Optional[int] = Field(default=None, description="记忆创建时间戳（毫秒）")
    show_content: Optional[str] = Field(default=None, description="前端展示用内容, 预留给产品侧记忆编辑场景")
    show_status: Optional[str] = Field(default=None, description="前端展示用状态, 如已删除, 星标等")
    keywords: Optional[List[str]] = Field(default=None, description="关键词列表，用于前端高亮匹配")


class MemoryWriteResponse(BaseModel):
    """记忆写入响应。"""

    log_id: str = Field(..., description="请求追踪 ID")
    status: str = Field(default="ok", description="处理状态：ok / failed")
    new_memories: List[MemoryItem] = Field(default_factory=list, description="本次新生成的记忆列表")
    duration_ms: Optional[float] = Field(default=0.0, description="接口处理耗时（毫秒）")


class MemoryRetrieveResponse(BaseModel):
    """记忆检索响应。"""

    log_id: str = Field(..., description="请求追踪 ID")
    memories: List[MemoryItem] = Field(default_factory=list, description="命中的记忆列表，按相关性排序")
    formatted_prompt: str = Field(default="", description="拼装好的 prompt 片段，可直接注入 LLM system/context")
    summary: Optional[str] = Field(default=None, description="简要summary内容，对当前上下文的简要描述")
    duration_ms: Optional[float] = Field(default=0.0, description="接口处理耗时（毫秒）")


class TimelineListRequest(BaseModel):
    """Timeline 列表查询请求，支持游标分页。"""

    log_id: Optional[str] = Field(default=None, description="请求追踪 ID")
    user_id: str = Field(..., description="用户唯一标识")
    assistant_id: str = Field(..., description="Bot 标识")
    product: str = Field(..., description="产品标识")
    group_id: Optional[str] = Field(default=None, description="群聊 ID")
    limit: int = Field(default=12, ge=1, le=100, description="每页返回条数，范围 1-100，默认 12")
    cursor_generated_at: Optional[str] = Field(default=None, description="分页游标：上一页最后一条的 generated_at")
    cursor_timeline_memory_id: Optional[str] = Field(default=None, description="分页游标：上一页最后一条的 timeline_memory_id")


class TimelineCreateRequest(BaseModel):
    """Timeline 手动创建请求。"""

    log_id: Optional[str] = Field(default=None, description="请求追踪 ID")
    user_id: str = Field(..., description="用户唯一标识")
    assistant_id: str = Field(..., description="Bot 标识")
    product: str = Field(..., description="产品标识")
    group_id: Optional[str] = Field(default=None, description="群聊 ID")
    content: str = Field(..., description="Timeline 内容文本")


class TimelineUpdateRequest(BaseModel):
    """Timeline 更新请求。"""

    log_id: Optional[str] = Field(default=None, description="请求追踪 ID")
    timeline_memory_id: str = Field(..., description="要更新的 timeline 条目 ID")
    display_content: str = Field(..., description="新的展示内容")


class TimelineDeleteRequest(BaseModel):
    """Timeline 删除请求。"""

    log_id: Optional[str] = Field(default=None, description="请求追踪 ID")
    timeline_memory_id: str = Field(..., description="要删除的 timeline 条目 ID")


class TimelineItem(BaseModel):
    """单条 timeline 条目。"""

    timeline_memory_id: str = Field(..., description="Timeline 条目唯一 ID")
    raw_content: str = Field(..., description="原始内容（LLM 生成的摘要）")
    display_content: str = Field(..., description="前端展示内容（可被用户编辑）")
    source_type: str = Field(..., description="来源类型，如 auto（系统生成）/ manual（用户手动创建）")
    generated_at: str = Field(..., description="生成时间，ISO 8601 格式")
    updated_at: Optional[str] = Field(default=None, description="最后更新时间，ISO 8601 格式")


class TimelineListResponse(BaseModel):
    """Timeline 列表响应，包含游标分页信息。"""

    items: List[TimelineItem] = Field(default_factory=list, description="Timeline 条目列表")
    next_cursor_generated_at: Optional[str] = Field(default=None, description="下一页游标 generated_at，为 null 表示已到末页")
    next_cursor_timeline_memory_id: Optional[str] = Field(default=None, description="下一页游标 timeline_memory_id，为 null 表示已到末页")


class TimelineMutationResponse(BaseModel):
    """Timeline 变更操作（创建/更新/删除）的通用响应。"""

    timeline_memory_id: str = Field(..., description="操作的 timeline 条目 ID")
    status: str = Field(default="ok", description="操作结果：ok / failed")
