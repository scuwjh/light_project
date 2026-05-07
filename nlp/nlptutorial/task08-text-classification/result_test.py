from pathlib import Path
import json
import re

CURRENT_DIR = Path(__file__).parent

god_count, author_count = 0, 0
with open(CURRENT_DIR / "labeled_data.json", "r", encoding="utf-8") as f:
    books = json.load(f)
    for book_id in range(1, 4):
        book = books[f"en_conversations_with_god_{book_id}"]
        for chapter_id in range(1, len(book) + 1):
            chapter_data = book[f"Chapter {chapter_id}"]
            for sentence in chapter_data:
                if sentence['character'] == 'god':
                    god_count += 1
                elif sentence['character'] == 'author':
                    author_count += 1
print(f"god count: {god_count}, author count: {author_count}")
    #for line in f.readlines():
        #output_text = json.loads(line)
        # matches = re.match(matchcharacter, output_text)
        # print(matches.group() if matches else "No match found")
        #print(len(output_text))
