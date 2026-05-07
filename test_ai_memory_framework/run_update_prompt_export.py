from __future__ import annotations

from pathlib import Path

import click

from src.memory_simulator.prompt_export import (
    build_appendices,
    build_combined_update_prompt,
    resolve_output_file,
)


@click.command()
@click.option("--update-prompt-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--append-file", "append_files", multiple=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--append-text", "append_texts", multiple=True)
@click.option("--output-file", type=click.Path(dir_okay=False, path_type=Path), default=None)
def cli(
    update_prompt_file: Path,
    append_files: tuple[Path, ...],
    append_texts: tuple[str, ...],
    output_file: Path | None,
) -> None:
    appendices = build_appendices(append_files=append_files, append_texts=append_texts)
    combined_prompt = build_combined_update_prompt(update_prompt_file=update_prompt_file, appendices=appendices)
    target = resolve_output_file(update_prompt_file=update_prompt_file, output_file=output_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(combined_prompt, encoding="utf-8")
    click.echo(f"Combined prompt written: {target}")
    click.echo(f"appendix_count = {len(appendices)}")


if __name__ == "__main__":
    cli()
