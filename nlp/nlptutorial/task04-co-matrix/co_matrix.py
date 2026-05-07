import json
from pathlib import Path
from collections import Counter
import click

import numpy as np
import spacy
from sklearn.decomposition import TruncatedSVD
from sklearn.manifold import TSNE
from sklearn.preprocessing import normalize
from bokeh.plotting import figure, output_file, save
from bokeh.models import ColumnDataSource, HoverTool, LabelSet

from word_seg import process_chapter_data

VOCABULARY_SIZE = 500
CURRENT_DIR = Path(__file__).parent
JSON_PATH = CURRENT_DIR.parent / "task02-get_dataset" / "dataset" / "en_conversations_with_god.json"

# Process JSON data and extract lemmas
def process_json(lemmas_path=None):
    if lemmas_path is not None:
        with open(lemmas_path, "r") as f:
            all_lemmas = [line.strip() for line in f.readlines()]
        return all_lemmas
    with open(JSON_PATH, "r") as f:
        json_data = json.load(f)
    all_lemmas = []
    for book_name, book in json_data.items():
        book_lemmas = []
        for chapter_name, chapter in book.items():
            chapter_lemmas = process_chapter_data(chapter) 
            book_lemmas.extend(chapter_lemmas)
        all_lemmas.extend(book_lemmas)
        lemmas_counts = Counter(book_lemmas)
        print(f"书名：{book_name}，词频统计：{lemmas_counts.most_common(20)}")
    with open("lemmas.txt", "w") as f:
        for lemma in all_lemmas:
            f.write(f"{lemma}\n")
    return all_lemmas

# Build vocabulary from lemmas
def build_vocabulary(all_lemmas, size):
    lemmas_counts = Counter(all_lemmas)
    print("Total unique lemmas:", len(lemmas_counts))
    most_common_lemmas = lemmas_counts.most_common(size)
    word2id = {word[0]: i for i, word in enumerate(most_common_lemmas)}
    # print(word2id)
    return most_common_lemmas, word2id

# Build co-occurrence matrix
def build_co_matrix(all_lemmas, word2id, window_size):
    vocab_size = len(word2id)
    co_matrix = np.zeros((vocab_size, vocab_size), dtype=np.int32)
    for i in range(len(all_lemmas)):
        current_word = all_lemmas[i]
        if current_word not in word2id:
            continue
        current_word_id = word2id[current_word]
        for j in range(max(0, i - window_size), min(len(all_lemmas), i + window_size + 1)):
            if i == j:
                continue
            context_word = all_lemmas[j]
            if context_word not in word2id:
                continue
            context_word_id = word2id[context_word]
            co_matrix[current_word_id][context_word_id] += 1
    return co_matrix

# Save word vectors to file
def save_vectors(file_path, word2id, vectors, n_dim=100):
    matrix_log = np.log1p(vectors)
    svd = TruncatedSVD(n_components=n_dim)
    reduced_vectors = svd.fit_transform(matrix_log)
    # vectors = reduced_vectors
    reduced_vectors = normalize(reduced_vectors, norm='l2', axis=1)
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(f"{len(word2id)} {n_dim}\n")
        for word, idx in word2id.items():
            vector_str = " ".join([str(v) for v in reduced_vectors[idx]])
            f.write(f"{word} {vector_str}\n")
    print(f"Word vectors saved to {file_path}")

# Perform dimensionality reduction
def dimension_reduction(co_matrix, n_components=100):
    svd = TruncatedSVD(n_components=n_components)
    word_vectors = svd.fit_transform(co_matrix)
    tsne = TSNE(n_components=2, random_state=42, perplexity=30)
    return tsne.fit_transform(word_vectors)

# Build visualization figure
def build_figure(vectors_2d, words):
    source = ColumnDataSource(data=dict(
        x=vectors_2d[:, 0], 
        y=vectors_2d[:, 1], 
        word=[word[0] for word in words], 
        count=[word[1] for word in words]
    ))
    output_file("word_vectors.html")
    p = figure(width=1200, height=1000, title=f"Word Vectors Visualization(top{len(words)} words)")
    p.scatter('x', 'y', source=source, size=10, color='blue')
    labels = LabelSet(x='x', y='y', text='word', source=source, text_font_size="8pt", text_align="center")
    p.add_layout(labels)
    hover = HoverTool()
    hover.tooltips = [
        ("word", "@word"),
        ("Count", "@count"),
        ("(x, y)", "(@x, @y)")
    ]
    p.add_tools(hover)
    save(p)

@click.command()
@click.option('-lp', '--lemmas-path', default=None, help='Path to lemmas file')
@click.option('-vs', '--vocabulary-size', default=VOCABULARY_SIZE, help='Vocabulary size')
@click.option('-ws', '--window-size', default=5, help='Context window size')
def main(lemmas_path=None, vocabulary_size=VOCABULARY_SIZE, window_size=5):
    print("Processing JSON data...")
    all_lemmas = process_json(lemmas_path)
    print("Building vocabulary...")
    most_common_lemmas, word2id = build_vocabulary(all_lemmas, vocabulary_size)
    print("Building co-occurrence matrix...")
    co_matrix = build_co_matrix(all_lemmas, word2id, window_size)
    print("Saving word vectors...")
    save_vectors("word_vectors.txt", word2id, co_matrix, n_dim=100)
    print("Performing dimensionality reduction...")
    vectors_2d = dimension_reduction(co_matrix)
    print("Building visualization figure...")
    build_figure(vectors_2d, most_common_lemmas)
    print("Visualization saved to word_vectors.html")
if __name__ == "__main__":
    main()