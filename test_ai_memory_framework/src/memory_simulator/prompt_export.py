from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PromptAppendix:
    title: str
    content: str


def build_combined_update_prompt(
    *,
    update_prompt_file: Path,
    appendices: list[PromptAppendix],
) -> str:
    base_prompt = update_prompt_file.read_text(encoding="utf-8").strip()
    sections = [
        "===== UPDATE PROMPT =====",
        f"source: {update_prompt_file.as_posix()}",
        "",
        base_prompt,
    ]
    for appendix in appendices:
        sections.extend(
            [
                "",
                f"===== {appendix.title} =====",
                "",
                appendix.content.strip(),
            ]
        )
    return "\n".join(sections).strip() + "\n"


def build_appendices(
    *,
    append_files: tuple[Path, ...],
    append_texts: tuple[str, ...],
) -> list[PromptAppendix]:
    appendices: list[PromptAppendix] = []
    for append_file in append_files:
        appendices.append(
            PromptAppendix(
                title=f"APPEND FILE: {append_file.as_posix()}",
                content=append_file.read_text(encoding="utf-8"),
            )
        )
    for index, append_text in enumerate(append_texts, start=1):
        appendices.append(
            PromptAppendix(
                title=f"APPEND TEXT {index}",
                content=append_text,
            )
        )
    return appendices


def resolve_output_file(
    *,
    update_prompt_file: Path,
    output_file: Path | None,
) -> Path:
    if output_file is not None:
        return output_file
    return Path("outputs/debug/prompt_exports") / f"{update_prompt_file.stem}__analysis_bundle.txt"
