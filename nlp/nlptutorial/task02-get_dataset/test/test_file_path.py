import pathlib
from pathlib import Path
import json

current_path = Path(__file__).parent.parent.resolve()
output_path = current_path / "dataset" / "en_conversations_with_god.json"
print(f"output_path: {output_path.exists()}")
print(output_path.stat().st_size)
with open(output_path, 'r', encoding="utf-8") as f:
    data = json.load(f)
    chapter = data["en_conversations_with_god_1"]["In Closing"]
    for key, value in data["en_conversations_with_god_1"].items():
        print(f"章节：{key}")
    # print(f"length of data: {len(data['en_conversations_with_god_1'])}")
    print(f"length of data: {data['en_conversations_with_god_1']['In Closing']}")