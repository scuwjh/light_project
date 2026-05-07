from pathlib import Path
import json

import fitz
import nltk
from nltk.tokenize import sent_tokenize

# nltk.download('punkt')
CURRENT_DIR = Path(__file__).parent
BOOKS_DIR = CURRENT_DIR / "text_pdf"
OPUTPUT_DIR = CURRENT_DIR / "para_data.json"
BOOKS_CONTENT = [
    {"begin": 7,"end": 143},
    {"begin": 11,"end": 176},
    {"begin": 8,"end": 252}
]

class TextColor:
    GOD = 255
    AUTHOR = 8388608
    CHAPTER = 16711680

class BookParser:
    def __init__(self):
        pass

    def reset_book_state(self):
        self.book_data = {}
        self.chapter_title = ""
        self.chapter_data = []
        self.current_role = ""
        self.current_text = []
        
    def flush_text(self):
        if self.current_text and self.current_role:
            para_text = " ".join(self.current_text).strip()
            self.chapter_data.append({"character": self.current_role, "text": para_text})
            self.current_text = []

    def save_chapter(self):
        self.flush_text()
        if self.chapter_title and self.chapter_data:
            self.book_data[self.chapter_title] = self.chapter_data
            self.chapter_data = []

    def parse_line(self, line):
        for span in line["spans"]:
            text = span["text"].strip()
            if not text:
                continue
            color = span["color"]
            span_role = ""
            if color == TextColor.CHAPTER:
                # print(f"Found chapter title: {text}")
                self.save_chapter()
                self.current_role = ""
                self.chapter_title = text
                continue
            if color == TextColor.GOD:
                span_role = "god"
            elif color == TextColor.AUTHOR:
                span_role = "author"
            else:
                continue
            if span_role != self.current_role:
                self.flush_text()
                # self.current_text = [text]
                self.current_role = span_role
                #continue
            self.current_text.append(text)

    def parse_book(self, file_path, book_content):
        self.reset_book_state()
        doc = fitz.open(file_path)
        for page_number in range(book_content["begin"], book_content["end"] + 1):
            page = doc.load_page(page_number - 1)
            blocks = page.get_text("dict")["blocks"]
            for block in blocks:
                if "lines" not in block:
                    continue
                for line in block["lines"]:
                    self.parse_line(line)
        self.save_chapter()
        return self.book_data

def main():
    parser = BookParser()
    result_json = {}
    for idx, book_content in enumerate(BOOKS_CONTENT):
        book_id = f"en_conversations_with_god_{idx + 1}"
        file_name = f"{book_id}.pdf"
        file_path = BOOKS_DIR / file_name

        if not file_path.exists():
            print(f"File not found: {file_path}")
            continue

        book_data = parser.parse_book(file_path, book_content)
        result_json[book_id] = book_data
    with open(OPUTPUT_DIR, "w", encoding="utf-8") as f:
        json.dump(result_json, f, ensure_ascii=False, indent=4)

if __name__ == "__main__":
    main()