from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List


class ConfigBase(BaseModel):
    config_type: str = Field(..., description="Type of config: model, model_version, prompt_version, judger")
    config_key: str = Field(..., description="Unique key for this config")
    config_value: Dict[str, Any] = Field(..., description="Config value with display_name, description, etc.")
    is_active: bool = Field(default=True, description="Whether this config is active")


class ConfigCreate(ConfigBase):
    pass


class ConfigUpdate(BaseModel):
    config_value: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ConfigResponse(ConfigBase):
    config_id: str
    meta: Dict[str, Any]

    class Config:
        from_attributes = True


class ConfigListResponse(BaseModel):
    configs: List[ConfigResponse]
    total: int


class ConfigOption(BaseModel):
    """Simplified format for dropdown options"""
    key: str
    label: str
    value: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ConfigOptionsResponse(BaseModel):
    config_type: str
    options: List[ConfigOption]
