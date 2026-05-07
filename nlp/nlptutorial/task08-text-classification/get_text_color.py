import fitz

doc = fitz.open("text_pdf/en_conversations_with_god_1.pdf")

page = doc[6]
blocks = page.get_text("dict")["blocks"]
color_map = {}
for block in blocks:
    print(block)
    for line in block["lines"]:
        for span in line["spans"]:
            color_code = span["color"]
            text = span["text"].strip()
            if not text:
                continue
            if color_code not in color_map:
                color_map[color_code] = text
for code, text in color_map.items():
    print(f"Color code: {code}, Sample text: {text}")
#print(dir(page))