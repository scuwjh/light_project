import json
from pathlib import Path
from collections import Counter

import spacy

# ===================configure===========================
CURRENT_DIR = Path(__file__).parent
JSON_PATH = CURRENT_DIR.parent / "task02-get_dataset" / "dataset" / "en_conversations_with_god.json"
# ===================configure===========================

def process_chapter_data(chapter_data):
    nlp = spacy.load("en_core_web_sm")
    chapter_lemmas = []
    for sentence in chapter_data:
        doc = nlp(sentence["text"])
        sentence_lemmas = [
            token.lemma_.lower() for token in doc
            if not token.is_stop and token.is_alpha
        ]
        chapter_lemmas.extend(sentence_lemmas)
    return chapter_lemmas

def main():
    with open(JSON_PATH, "r") as f:
        json_data = json.load(f)
    for book_name, book in json_data.items():
        book_lemmas = []
        for chapter_name, chapter in book.items():
            chapter_lemmas = process_chapter_data(chapter)
            book_lemmas.extend(chapter_lemmas)
        lemmas_counts = Counter(book_lemmas)
        print(f"书名：{book_name}，词频统计：{lemmas_counts.most_common(20)}")

if __name__ == "__main__":
    main()