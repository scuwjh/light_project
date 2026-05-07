import itertools
import click
from pathlib import Path

import numpy as np
import pandas as pd
import nltk
from gensim.models import KeyedVectors
from sklearn.manifold import TSNE
from sklearn.cluster import KMeans
from sklearn.svm import SVC
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score
from bokeh.plotting import figure, output_file, save
from bokeh.models import ColumnDataSource, HoverTool, LabelSet
from bokeh.palettes import Category10, Turbo256

'''
nltk.download('averaged_perceptron_tagger')
nltk.download('tagsets')
nltk.download('punkt')
'''

CURRENT_DIR = Path(__file__).parent
MY_VEC_RESULTS_PATH = CURRENT_DIR / "my_vector_results.txt"
VALIDATION_PATH = CURRENT_DIR / "validation_results.txt"

# Visualize word vectors using t-SNE and Bokeh
def build_figure(file_path, output_html="word_vectors.html", top_n = 5000, n_clusters=10):
    print("Loading word vectors...")
    wv = KeyedVectors.load_word2vec_format(file_path, binary=False)
    words = wv.index_to_key[:top_n]
    word_vectors = np.array([wv[word] for word in words])

    print("Clustering word vectors...")
    kmeans = KMeans(n_clusters=n_clusters, random_state=0, n_init=10)
    kmeans.fit(word_vectors)
    labels = kmeans.labels_

    print("Reducing dimensions with t-SNE...")
    tsne = TSNE(n_components=2, random_state=0, init='pca', learning_rate='auto')
    vectors_2d = tsne.fit_transform(word_vectors)

    df = pd.DataFrame(vectors_2d, columns=['x', 'y'])
    df['word'] = words
    df['cluster'] = labels.astype(str)

    if n_clusters <= 10:
        palette = Category10[10]
        df['color'] = [palette[l % 10] for l in labels]
    else:
        palette = [Turbo256[int(i * 255 / (n_clusters - 1))] for i in range(n_clusters)]
        df['color'] = [palette[l] for l in labels]

    output_file(output_html, title="Word Vectors Visualization")
    tools = "pan,wheel_zoom,box_zoom,reset,hover,save"
    p = figure(width=1200, height=1000, title=f"Word Vectors Visualization(top{top_n} words)", tools=tools)

    df = df.sort_values(by='cluster')
    unique_clusters = df['cluster'].unique()
    for cluster in unique_clusters:
        cluster_df = df[df['cluster'] == cluster]
        cluster_source = ColumnDataSource(cluster_df)
        p.scatter('x', 'y', source=cluster_source, size=10, color=cluster_df['color'].iloc[0], alpha=0.6, legend_label=f'Cluster {cluster}')

    hover = p.select_one(HoverTool)
    hover.tooltips = [
        ("word", "@word"),
        ("cluster", "@cluster"),
        ("(x, y)", "(@x, @y)")
    ]
    label_layer = LabelSet(x='x', y='y', text='word', source=ColumnDataSource(df), text_font_size="8pt", text_align="center")
    p.add_layout(label_layer)
    p.legend.title = 'Clusters'
    p.legend.location = "top_left"
    p.legend.click_policy="hide"
    save(p)

# Train and evaluate SVM for POS tagging
def svm_train(wv, top_n=5000, test_size=0.3, random_state=42, file_path=None, vector_path=None):
    np.random.seed(random_state)
    # wv = KeyedVectors.load_word2vec_format(file_path, binary=False)
    words = wv.index_to_key[:top_n]
    X = []
    y = []
    for word in words:
        tag = nltk.pos_tag([word])[0][1]
        label = -1

        if tag.startswith('NN'):
            label = 0  # Noun
        elif tag.startswith('VB'):
            label = 1  # Verb
        elif tag.startswith('JJ'):
            label = 2  # Adjective

        if label != -1:
            X.append(wv[word])
            y.append(label)
    X = np.array(X)
    y = np.array(y)
    # Data balancing
    #========================================
    idx_noun = np.where(y == 0)[0]
    idx_verb = np.where(y == 1)[0]
    idx_adj = np.where(y == 2)[0]
    min_count = min(len(idx_noun), len(idx_verb), len(idx_adj))
    # random sampling
    '''
    idx_noun = np.random.choice(idx_noun, min_count, replace=False)
    idx_verb = np.random.choice(idx_verb, min_count, replace=False) 
    idx_adj = np.random.choice(idx_adj, min_count, replace=False)
    '''
    idx_noun = idx_noun[:min_count]
    idx_verb = idx_verb[:min_count]
    idx_adj = idx_adj[:min_count]
    idx = np.concatenate([idx_noun, idx_verb, idx_adj])
    X = X[idx]
    y = y[idx]
    #========================================
    print(f"Total samples for SVM: {len(y)}")
    print(f"Class distribution: {np.bincount(y)}")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size, random_state=random_state)
    print(f"Training SVM on {len(y_train)} samples, testing on {len(y_test)} samples...")
    clf = SVC(kernel='linear', class_weight='balanced', random_state=random_state)
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    print(f"SVM POS Tagging Accuracy: {accuracy * 100:.2f}%")
    print(classification_report(y_test, y_pred, target_names=['Noun', 'Verb', 'Adjective']))

    X_random = np.random.randn(*X.shape)

    Xr_train, Xr_test, yr_train, yr_test = train_test_split(X_random, y, test_size=test_size, random_state=random_state)
    clf_random = SVC(kernel='linear', class_weight='balanced', random_state=random_state)
    clf_random.fit(Xr_train, yr_train)
    yr_pred = clf_random.predict(Xr_test)
    accuracy_random = accuracy_score(yr_test, yr_pred)
    print(f"SVM on Random Vectors Accuracy: {accuracy_random * 100:.2f}%")
    print(classification_report(yr_test, yr_pred, target_names=['Noun', 'Verb', 'Adjective']))
    
    with open(file_path, 'a') as f:
        f.write(f"File: {vector_path}\n")
        f.write(f"SVM POS Tagging Accuracy: {accuracy * 100:.2f}%\n")
        f.write(classification_report(y_test, y_pred, target_names=['Noun', 'Verb', 'Adjective']))
        f.write(f"SVM on Random Vectors Accuracy: {accuracy_random * 100:.2f}%\n")
        f.write(classification_report(yr_test, yr_pred, target_names=['Noun', 'Verb', 'Adjective']))
        f.write("\n" + "="*50 + "\n\n")
    return accuracy

@click.group()
def cli():
    pass

@cli.command()
@click.option('--top_n', default=6000, help='Top N words to consider')
@click.option('--test_size', default=0.3, help='Test size for train/test split')
@click.option('--seed', default=42, help='Random state for reproducibility')
@click.option('--vector_path', default=None, help='Path to word vector file')
def assess(top_n, test_size, seed, vector_path):
    if vector_path is None:
        vector_file = CURRENT_DIR.parent / "task06-train-word2vec" / "word_vectors" / "dim100_ws5_bs50_ns5_lr0.1_it8000.txt"
    else:
        vector_file = CURRENT_DIR.parent / "task06-train-word2vec" / "word_vectors" / vector_path
    wv = KeyedVectors.load_word2vec_format(vector_file, binary=False)
    svm_train(wv, top_n=top_n, test_size=test_size, random_state=seed, file_path=MY_VEC_RESULTS_PATH, vector_path=vector_file)

@cli.command(help="自动评估多组上游任务")
@click.option('--top_n', default=6000, help='Top N words to consider')
@click.option('--test_size', default=0.3, help='Test size for train/test split')
@click.option('--seed', default=42, help='Random state for reproducibility')
def assess_all(top_n, test_size, seed):
    dim_vectors = [50, 100, 200]
    learning_rates = [0.05, 0.1]
    window_size = [3, 5] 
    negative_samples = [5, 10]
    combinations = list(itertools.product(dim_vectors, learning_rates, window_size, negative_samples))
    total_combs = len(combinations)

    results = []
    print(f"{'Progress':<10} | {'Dim_Vector':<4} | {'Learning_Rate':<5} | {'Window_Size':<4} | {'Negative_Samples':<4} | {'Accuracy':<4}")
    print("-" * 50)
    for i, (dv, lr, ws, ns) in enumerate(combinations):
        vector_name = f"dim{dv}_ws{ws}_bs50_ns{ns}_lr{lr}_it8000.txt"
        vector_path = CURRENT_DIR.parent / "task06-train-word2vec" / "word_vectors" / vector_name
        wv = KeyedVectors.load_word2vec_format(vector_path, binary=False)
        acc = svm_train(wv, top_n, test_size, seed, file_path=MY_VEC_RESULTS_PATH, vector_path=vector_path)
        results.append({
            "Dim": dv,
            "LR": lr,
            "Window": ws,
            "Negative": ns,
            "Accuracy(%)": acc * 100,
        })
        print(f"[{i+1}/{total_combs}] | {dv:<4} | {lr:<5} | {ws:<4} | {ns:<4} | {acc*100:<4.2f}")
    df = pd.DataFrame(results)
    print(df.to_string(index=True))

# Verify the effectiveness of the trained word vectors against GloVe
@cli.command(help="验证评估脚本的有效性")
@click.option('--top_n', default=6000, help='Top N words to consider')
@click.option('--test_size', default=0.3, help='Test size for train/test split')
@click.option('--seed', default=42, help='Random state for reproducibility')
def verification(top_n, test_size, seed):
    print("Validity of the assessment...")
    glove_dim = [50, 100, 200]
    for i in glove_dim:
        glove_path = CURRENT_DIR / "glove_data" / f"glove.6B.{i}d.txt"
        gl_wv = KeyedVectors.load_word2vec_format(glove_path, binary=False, no_header=True)
        my_vector_path = CURRENT_DIR.parent / "task06-train-word2vec" / "word_vectors" / f"dim{i}_ws5_bs50_ns5_lr0.1_it8000.txt"
        my_wv = KeyedVectors.load_word2vec_format(my_vector_path, binary=False)
        acc = svm_train(gl_wv, top_n=top_n, test_size=test_size, random_state=seed, file_path=VALIDATION_PATH, vector_path=glove_path)
        my_acc = svm_train(my_wv, top_n=top_n, test_size=test_size, random_state=seed, file_path=VALIDATION_PATH, vector_path=my_vector_path)
        print(f"GloVe Dimension: {i}, SVM Accuracy: {acc*100:.2f}%")
        print(f"My Word2Vec Dimension: {i}, SVM Accuracy: {my_acc*100:.2f}%")

# Evaluate co-occurrence matrix based word vectors
@cli.command(help="评估共现矩阵模型")
@click.option('--top_n', default=6000, help='Top N words to consider')
@click.option('--test_size', default=0.3, help='Test size for train/test split')
@click.option('--seed', default=42, help='Random state for reproducibility')
def co_matrix_assess(top_n, test_size, seed):
    print("Evaluating Co-occurrence Matrix model...")
    co_matrix_path = CURRENT_DIR.parent / "task04-co-matrix" / "word_vectors.txt"
    co_wv = KeyedVectors.load_word2vec_format(co_matrix_path, binary=False)
    svm_train(co_wv, top_n=top_n, test_size=test_size, random_state=seed, file_path=VALIDATION_PATH, vector_path=co_matrix_path)

if __name__ == "__main__":
    cli()