"""Skill Loader Node - Load skill documents based on selection"""

from pathlib import Path
from typing import Any

import aiofiles

from config import MAX_SKILL_TOKENS
from state import GraphState

SKILLS_DIR = Path(__file__).parent.parent / "skills"


async def load_skill_document(skill_id: str) -> str:
    """Load a single skill document by ID"""
    # Check transition skills
    transition_path = SKILLS_DIR / "transition" / f"{skill_id}.md"
    if transition_path.exists():
        async with aiofiles.open(transition_path, encoding='utf-8') as f:
            return await f.read()

    # Check advice skills
    advice_path = SKILLS_DIR / "advice" / f"{skill_id}.md"
    if advice_path.exists():
        async with aiofiles.open(advice_path, encoding='utf-8') as f:
            return await f.read()

    return ""


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """
    Rough truncation based on character count.
    Assumes ~4 characters per token for English text.
    """
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text

    # Truncate and add indicator
    return text[:max_chars - 20] + "\n\n[... truncated]"


async def skill_loader_node(state: GraphState) -> dict[str, Any]:
    """
    Skill Loader Node - Loads and combines skill documents

    Loads selected skills and combines them into a single content block,
    respecting the token budget.
    """
    selected_skills = state.get("selected_skills", [])

    if not selected_skills:
        return {"loaded_skill_content": ""}

    # Load each skill
    skill_contents = []
    for skill_id in selected_skills:
        content = await load_skill_document(skill_id)
        if content:
            skill_contents.append(f"### Skill: {skill_id}\n{content}")

    if not skill_contents:
        return {"loaded_skill_content": ""}

    # Combine and truncate
    combined = "\n\n---\n\n".join(skill_contents)
    truncated = truncate_to_tokens(combined, MAX_SKILL_TOKENS)

    return {"loaded_skill_content": truncated}
