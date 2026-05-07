"""Rules API endpoints."""

import sys
from pathlib import Path
from typing import List

from fastapi import APIRouter

from models.schemas import RuleInfo, RuleType

router = APIRouter(prefix="/api/rules", tags=["rules"])


@router.get("", response_model=List[RuleInfo])
async def list_rules() -> List[RuleInfo]:
    """List all available evaluation rules."""
    # Import from the existing config module
    project_root = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(project_root))

    try:
        from src.agent.config import RULE_NAME_MAP, EVALUATION_TYPE_MAP

        rules = []
        eval_type_map = EVALUATION_TYPE_MAP()

        for rule_id, rule_name in RULE_NAME_MAP.items():
            # Get rule type - handle both enum and string
            rule_type_val = eval_type_map.get(rule_id, "VIOLATION")

            # Extract string value from enum if needed
            if hasattr(rule_type_val, 'value'):
                type_str = rule_type_val.value.upper()
            else:
                type_str = str(rule_type_val).upper()

            # Map to RuleType
            if 'HYBRID' in type_str:
                rule_type = RuleType.HYBRID
            elif 'QUALITY' in type_str:
                rule_type = RuleType.QUALITY
            else:
                rule_type = RuleType.VIOLATION

            # Create description based on type
            type_desc_map = {
                RuleType.VIOLATION: "违规检测规则",
                RuleType.QUALITY: "质量分析规则",
                RuleType.HYBRID: "混合规则",
            }

            rules.append(
                RuleInfo(
                    id=rule_id,
                    name=rule_name,
                    type=rule_type,
                    description=f"{rule_name} - {type_desc_map.get(rule_type, '')}",
                )
            )

        return rules

    except ImportError as e:
        # Fallback to hardcoded rules if config not available
        print(f"Warning: Could not import config, using fallback rules: {e}")
        return [
            RuleInfo(
                id="rush_order",
                name="催单",
                type=RuleType.HYBRID,
                description="催单 - 混合规则",
            ),
            RuleInfo(
                id="time_frame",
                name="时间框架",
                type=RuleType.QUALITY,
                description="时间框架 - 质量分析规则",
            ),
            RuleInfo(
                id="perspective_confusion",
                name="视角混淆",
                type=RuleType.VIOLATION,
                description="视角混淆 - 违规检测规则",
            ),
            RuleInfo(
                id="repeat_question",
                name="重复提问",
                type=RuleType.VIOLATION,
                description="重复提问 - 违规检测规则",
            ),
            RuleInfo(
                id="detail_description",
                name="细节描写",
                type=RuleType.VIOLATION,
                description="细节描写 - 违规检测规则",
            ),
            RuleInfo(
                id="give_suggestion",
                name="行动建议",
                type=RuleType.QUALITY,
                description="行动建议 - 质量分析规则",
            ),
            RuleInfo(
                id="go_procedure",
                name="流程检查",
                type=RuleType.VIOLATION,
                description="流程检查 - 违规检测规则",
            ),
            RuleInfo(
                id="name_hallucination",
                name="姓名幻觉",
                type=RuleType.VIOLATION,
                description="姓名幻觉 - 违规检测规则",
            ),
            RuleInfo(
                id="explore_question",
                name="探索性问题",
                type=RuleType.QUALITY,
                description="探索性问题 - 质量分析规则",
            ),
            RuleInfo(
                id="context_fit",
                name="上下文匹配",
                type=RuleType.QUALITY,
                description="上下文匹配 - 质量分析规则",
            ),
            RuleInfo(
                id="empathy_evaluate",
                name="共情评估",
                type=RuleType.QUALITY,
                description="共情评估 - 质量分析规则",
            ),
            RuleInfo(
                id="visual_image",
                name="画面感",
                type=RuleType.QUALITY,
                description="画面感 - 质量分析规则",
            ),
            RuleInfo(
                id="star_sign",
                name="星座",
                type=RuleType.VIOLATION,
                description="星座 - 违规检测规则",
            ),
        ]
