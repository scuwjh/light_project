import json
from pathlib import Path
from collections import Counter

import spacy
from gensim import Word2Vec 
# ===================configure===========================
CURRENT_DIR = Path(__file__).parent
JSON_PATH = CURRENT_DIR.parent / "task02-get_dataset" / "dataset" / "en_conversations_with_god.json"
# ===================configure===========================

def process(chapter_data):
    pass

def main():
    dataset = []
    with open(JSON_PATH, "r") as f:
        json_data = json.load(f)
    for book_name, book in json_data.items():
        book_lemmas = []
        for chapter_name, chapter in book.items():
            chapter_lemmas = process(chapter)
            book_lemmas.extend(chapter_lemmas)
        lemmas_counts = Counter(book_lemmas)
        print(f"书名：{book_name}，词频统计：{lemmas_counts.most_common(20)}")

if __name__ == "__main__":
    main()