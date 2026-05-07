from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import click

from pytools.tools import save2jsonl


DEFAULT_INPUT_DIR = Path("data/chat_records")
DEFAULT_OUTPUT_FILE = Path("data/hibae_chat_records.jsonl")
DEFAULT_TIMEZONE = ZoneInfo("Asia/Shanghai")
TEXT_MESSAGE_TYPE = "文字消息"
VOICE_MESSAGE_TYPE = "语音消息"
CALL_MESSAGE_TYPE = "通话消息"
USER_SENDER = "用户"
BOT_SENDER = "bae"
VOICE_TEXT_PATTERN = re.compile(r"^文本：(?P<text>.*?)(?:；语音链接：.*)?(?:；时长\(秒\)：.*)?$", re.DOTALL)


def normalize_text(text: str) -> str:
    """清理文本中的无效空白，保留原始换行语义。"""
    compact_lines = [line.strip() for line in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    normalized = "\n".join(compact_lines).strip()
    return normalized


def parse_created_at_to_ts_ms(created_at: str) -> int:
    """将导出的本地时间字符串转换为毫秒时间戳。"""
    dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=DEFAULT_TIMEZONE)
    return int(dt.timestamp() * 1000)


def extract_text_from_row(row: dict) -> str:
    """按消息类型提取文本内容，只保留可直接进入训练/回放的数据。"""
    message_type = str(row.get("消息类型") or "").strip()
    content = str(row.get("消息内容") or "")

    if message_type == TEXT_MESSAGE_TYPE:
        return normalize_text(content)

    if message_type == VOICE_MESSAGE_TYPE:
        matched = VOICE_TEXT_PATTERN.match(content.strip())
        if matched is None:
            return ""
        return normalize_text(matched.group("text"))

    if message_type == CALL_MESSAGE_TYPE:
        return ""

    return ""


def normalize_row(row: dict) -> dict | None:
    """将单条原始消息转换为 benchmark 可读的 conversation 消息格式。"""
    text = extract_text_from_row(row)
    if not text:
        return None

    sender = str(row.get("发送者身份") or "").strip()
    return {
        "from_user": sender == USER_SENDER,
        "text": text,
        "ts_ms": parse_created_at_to_ts_ms(str(row.get("created_at") or "").strip()),
        "message_id": str(row.get("message_id") or "").strip(),
        "sender": sender,
        "source_message_type": str(row.get("消息类型") or "").strip(),
    }


def build_conversation_rows(input_dir: Path) -> list[dict]:
    """遍历导出文件，生成每个用户一行的 conversation 数据。"""
    dataset_rows: list[dict] = []
    for path in sorted(input_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_rows = payload.get("rows") or []
        conversation: list[dict] = []
        for raw_row in raw_rows:
            message = normalize_row(raw_row)
            if message is None:
                continue
            conversation.append(message)

        if not conversation:
            continue

        conversation.sort(key=lambda item: (int(item["ts_ms"]), str(item.get("message_id") or "")))
        user_id = str(payload.get("user_id") or path.stem)
        dataset_rows.append(
            {
                "info": {
                    "user_id": user_id,
                    "bot_name": BOT_SENDER,
                    "source": "hibae_chat_records",
                    "source_file": path.name,
                    # 用户决策点：本次整理后的正式输出文件名固定为 hibae_chat_records.jsonl。
                    "output_file": DEFAULT_OUTPUT_FILE.name,
                },
                "conversation": conversation,
            }
        )
    return dataset_rows


@click.command()
@click.option("--input-dir", default=DEFAULT_INPUT_DIR, type=click.Path(exists=True, file_okay=False, path_type=Path), show_default=True)
@click.option("--output-file", default=DEFAULT_OUTPUT_FILE, type=click.Path(dir_okay=False, path_type=Path), show_default=True)
def cli(input_dir: Path, output_file: Path) -> None:
    """将 HiBae 导出聊天记录清洗为仓库内统一 jsonl 对话格式。"""
    rows = build_conversation_rows(input_dir)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    save2jsonl(rows, str(output_file))
    click.echo(f"conversation_count = {len(rows)}")
    click.echo(f"output_file = {output_file}")


if __name__ == "__main__":
    cli()
