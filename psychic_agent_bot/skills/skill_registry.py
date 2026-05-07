"""Skill Registry - Manages skill metadata and loading"""

from dataclasses import dataclass
from pathlib import Path

from config import ADVICE_SKILLS, ALL_SKILLS, TRANSITION_SKILLS


@dataclass
class SkillInfo:
    """Metadata for a skill"""

    skill_id: str
    name: str
    category: str  # "transition" or "advice"
    description: str
    applicable_experts: list[str]


SKILLS_DIR = Path(__file__).parent


# Skill metadata registry
SKILL_METADATA = {
    # Transition Skills
    "empathy": SkillInfo(
        skill_id="empathy",
        name="Empathy",
        category="transition",
        description="Mirror user's emotions to build trust with heartbroken/anxious users",
        applicable_experts=["process", "interpret"],
    ),
    "somatic_bridge": SkillInfo(
        skill_id="somatic_bridge",
        name="Somatic Bridge",
        category="transition",
        description="Use physical instructions (breathing, posture) to ground anxious users",
        applicable_experts=["process"],
    ),
    "validation_bond": SkillInfo(
        skill_id="validation_bond",
        name="Validation Bond",
        category="transition",
        description="Affirm the connection between user and their person of interest",
        applicable_experts=["process", "exploratory"],
    ),
    "diagnostic_bridge": SkillInfo(
        skill_id="diagnostic_bridge",
        name="Diagnostic Bridge",
        category="transition",
        description="Ask calibrating questions to refine prediction accuracy",
        applicable_experts=["process", "exploratory"],
    ),
    "cold_read": SkillInfo(
        skill_id="cold_read",
        name="Cold Read",
        category="transition",
        description="Use zodiac/numerology for personality analysis when lacking specifics",
        applicable_experts=["process"],
    ),
    "methodology_bridge": SkillInfo(
        skill_id="methodology_bridge",
        name="Methodology Bridge",
        category="transition",
        description="Display tools and methods to build authority with skeptical users",
        applicable_experts=["process"],
    ),
    "energetic_handshake": SkillInfo(
        skill_id="energetic_handshake",
        name="Energetic Handshake",
        category="transition",
        description="Describe the process of connecting to establish professional authority",
        applicable_experts=["process"],
    ),
    "yes_before_how": SkillInfo(
        skill_id="yes_before_how",
        name="Yes Before How",
        category="transition",
        description="Give conclusion first, then explain - for impatient users",
        applicable_experts=["interpret", "payment"],
    ),
    "tease_interference": SkillInfo(
        skill_id="tease_interference",
        name="Tease Interference",
        category="transition",
        description="Hint at hidden factors or third parties to create suspense",
        applicable_experts=["interpret", "payment"],
    ),
    "scope_setting": SkillInfo(
        skill_id="scope_setting",
        name="Scope Setting",
        category="transition",
        description="Define service boundaries for sensitive topics (health/legal)",
        applicable_experts=["process"],
    ),
    # Advice Skills
    "strategic_inhibition": SkillInfo(
        skill_id="strategic_inhibition",
        name="Strategic Inhibition",
        category="advice",
        description="Advise stopping contact to create space - for breakup/no-contact situations",
        applicable_experts=["interpret"],
    ),
    "tactical_execution": SkillInfo(
        skill_id="tactical_execution",
        name="Tactical Execution",
        category="advice",
        description="Provide specific action parameters for necessary reconnection",
        applicable_experts=["interpret"],
    ),
    "boundaries_empowerment": SkillInfo(
        skill_id="boundaries_empowerment",
        name="Boundaries Empowerment",
        category="advice",
        description="Help user regain control in manipulation/infidelity situations",
        applicable_experts=["interpret"],
    ),
    "internal_redirection": SkillInfo(
        skill_id="internal_redirection",
        name="Internal Redirection",
        category="advice",
        description="Transform outward energy into inward healing when reality can't change",
        applicable_experts=["interpret"],
    ),
}


class SkillRegistry:
    """Registry for managing skills"""

    def __init__(self):
        self.skills_dir = SKILLS_DIR
        self._cache: dict[str, str] = {}

    def get_skill_info(self, skill_id: str) -> SkillInfo | None:
        """Get metadata for a skill"""
        return SKILL_METADATA.get(skill_id)

    def load_skill(self, skill_id: str) -> str:
        """Load skill document content"""
        if skill_id in self._cache:
            return self._cache[skill_id]

        info = self.get_skill_info(skill_id)
        if not info:
            return ""

        # Determine path based on category
        if info.category == "transition":
            path = self.skills_dir / "transition" / f"{skill_id}.md"
        else:
            path = self.skills_dir / "advice" / f"{skill_id}.md"

        if not path.exists():
            return ""

        content = path.read_text(encoding="utf-8")
        self._cache[skill_id] = content
        return content

    def get_skills_for_expert(self, expert: str) -> list[str]:
        """Get list of skill IDs applicable to an expert"""
        return [
            skill_id
            for skill_id, info in SKILL_METADATA.items()
            if expert in info.applicable_experts
        ]

    def get_all_transition_skills(self) -> list[str]:
        """Get all transition skill IDs"""
        return TRANSITION_SKILLS.copy()

    def get_all_advice_skills(self) -> list[str]:
        """Get all advice skill IDs"""
        return ADVICE_SKILLS.copy()

    def get_all_skills(self) -> list[str]:
        """Get all skill IDs"""
        return ALL_SKILLS.copy()


# Singleton instance
_registry: SkillRegistry | None = None


def get_skill_registry() -> SkillRegistry:
    """Get the singleton skill registry instance"""
    global _registry
    if _registry is None:
        _registry = SkillRegistry()
    return _registry
