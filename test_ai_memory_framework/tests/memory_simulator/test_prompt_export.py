from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from run_update_prompt_export import cli
from src.memory_simulator.prompt_export import (
    PromptAppendix,
    build_combined_update_prompt,
    resolve_output_file,
)


def test_build_combined_update_prompt_includes_base_and_appendices(tmp_path: Path) -> None:
    update_prompt_file = tmp_path / "update.txt"
    update_prompt_file.write_text("base prompt", encoding="utf-8")

    content = build_combined_update_prompt(
        update_prompt_file=update_prompt_file,
        appendices=[
            PromptAppendix(title="APPEND FILE: extra.txt", content="extra content"),
            PromptAppendix(title="APPEND TEXT 1", content="manual note"),
        ],
    )

    assert "===== UPDATE PROMPT =====" in content
    assert "source: " in content
    assert "base prompt" in content
    assert "===== APPEND FILE: extra.txt =====" in content
    assert "extra content" in content
    assert "===== APPEND TEXT 1 =====" in content
    assert "manual note" in content


def test_resolve_output_file_uses_debug_directory_by_default() -> None:
    target = resolve_output_file(update_prompt_file=Path("prompts/update_lab/mem0_official_update.txt"), output_file=None)

    assert target == Path("outputs/debug/prompt_exports/mem0_official_update__analysis_bundle.txt")


def test_cli_writes_combined_prompt_file(tmp_path: Path) -> None:
    update_prompt_file = tmp_path / "update.txt"
    update_prompt_file.write_text("base prompt", encoding="utf-8")
    appendix_file = tmp_path / "appendix.txt"
    appendix_file.write_text("appendix body", encoding="utf-8")
    output_file = tmp_path / "bundle.txt"

    result = CliRunner().invoke(
        cli,
        [
            "--update-prompt-file",
            str(update_prompt_file),
            "--append-file",
            str(appendix_file),
            "--append-text",
            "manual appendix",
            "--output-file",
            str(output_file),
        ],
    )

    assert result.exit_code == 0
    content = output_file.read_text(encoding="utf-8")
    assert "base prompt" in content
    assert "appendix body" in content
    assert "manual appendix" in content
