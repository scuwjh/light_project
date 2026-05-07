import os 
import json
import re
from pathlib import Path
# ===================configure===========================
CURRENT_DIR = Path(__file__).parent.parent.resolve()
INPUT_DIR = CURRENT_DIR / "corpus" / "conversation_with_god"
OUTPUT_DIR = CURRENT_DIR / "dataset"
BOOK_NAME = "en_conversations_with_god"
NOISE_KEYWORD = ["CONVERSATIONS WITH GOD", "angels-heaven.org", "cosmic-people.com"]
CHAPTER_PATTERN = re.compile(r'Chapter \d+')
MIN_CONTENT_LENGTH = 100
SENTENCE_PATTERN = re.compile(r'([!?\.]+)')
PARAGRAPH_END_PATTERN = re.compile(r'[!?\.]')
INCLOSING_PATTERN = re.compile(r'In Closing')
# =======================================================

# Check if the line is noise
def is_noise(line):
    """Is invalid information or not."""
    line = line.strip()
    if not line: return True
    for kw in NOISE_KEYWORD:
        if kw in line:
            return True
    if len(line) < 5 and line.isdigit():
        return True
    if re.compile(r'\(\d+\)').match(line):
        return True
    if re.compile(r'\(\*+\)$').match(line):
        return True
    return False

# Split text into sentences
def split_text_to_sentences(text):
    text = text.strip() 
    if not text: return []
    parts = SENTENCE_PATTERN.split(text)
    current_data = ""
    sentences = []
    for part in parts:
        if SENTENCE_PATTERN.match(part):
            current_data += part
            sentences.append(current_data)
            current_data = ""
        else:
            if part.strip():
                current_data += part
    if current_data.strip():
        sentences.append(current_data)

    return sentences

# Split chapter data into list of sentences  
def split_chapter_data(chapter_text):
    sentence_list = []
    sentences = split_text_to_sentences(chapter_text)
    for s in sentences:
        s = s.strip()
        sentence_list.append(
            {
                "character": "null",
                "text": s 
            }
        )
    return sentence_list

# Parse txt file to json structure
def parse_txt_to_json(file_path):
    """The json format: dict-dict-list-dict"""

    with open(file_path, 'r', encoding="utf-8") as f:
        lines = f.readlines() 
    book_title = os.path.basename(file_path).replace(".txt", "")
    book_data = {}

    current_title = ""
    current_chapter_lines = []
    current_pure_len  = 0
    
    for line in lines:
        line = line.strip()
        if is_noise(line):
            continue                     
        if CHAPTER_PATTERN.match(line) or INCLOSING_PATTERN.match(line):
            if CHAPTER_PATTERN.match(current_title) and current_pure_len >= MIN_CONTENT_LENGTH:
                chapter_text = " ".join(current_chapter_lines)
                chapter_sentences = split_chapter_data(chapter_text)
                book_data[current_title] = chapter_sentences
            if INCLOSING_PATTERN.match(line) and current_pure_len >= MIN_CONTENT_LENGTH:
                break
            current_title = line
            book_data[current_title] = []
            current_chapter_lines = []
            current_pure_len = 0
            continue
        current_chapter_lines.append(line)
        current_pure_len += len(line)
    return book_title, book_data

def main():
    output_path = os.path.join(OUTPUT_DIR, BOOK_NAME + ".json")
    book_json = {}
    for i in range(3):
        input_path = os.path.join(INPUT_DIR, BOOK_NAME + "_" + str(i+1) + ".txt")
        book_title, book_data = parse_txt_to_json(input_path)
        book_json[book_title] = book_data
    print(f"Total books: {len(book_json)}")
    if os.path.exists(output_path):
        with open(output_path, 'w', encoding="utf-8") as f:
            json.dump(book_json, f, indent=4, ensure_ascii=False)

if __name__ == "__main__":
    main()