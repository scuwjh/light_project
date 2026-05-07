import random
from collections import Counter
from pathlib import Path
import click
import itertools

import numpy as np
import torch
from torch.utils.tensorboard import SummaryWriter

from word2vec_myimpl import sgd, sgd_wrapper, skipgram, neg_sampling, naive_softmax

LEMMA_PATH = Path(__file__).parent.parent / "task04-co-matrix" / "lemmas.txt"
VOCABULARY_SIZE = 6000
class Dataset:
    def __init__(self, file_path, window_size=5):

        self.window_size = window_size
        with open(file_path, 'r', encoding='utf-8') as f:
            self.words = [line.strip() for line in f if line.strip()]
            print(f"Total {len(self.words)} lines loaded from {file_path}.")

        word_counts = Counter(self.words)
        word_counts = word_counts.most_common(VOCABULARY_SIZE - 1)
        self._word2id = {"<UNK>": 0}
        self._word2id.update({word: i+1 for i, (word, _) in enumerate(word_counts)})
        self._id2word = {i: word for word, i in self._word2id.items()}

        self._tokens = np.array([self._word2id.get(word, 0) for word in self.words])

        real_words = list(word_counts)
        self._sample_table = []
        sample_table_size = 1e6

        # 对词频做0.75次方处理，会压低高频词的概率，提升低频词的概率
        pow_frequency = np.array([count**0.75 for word, count in real_words])
        words_pow = sum(pow_frequency)
        ratio = pow_frequency / words_pow

        count_in_table = np.round(ratio * sample_table_size).astype(int)
        indices = np.arange(1, len(real_words) + 1)
        self._sample_table = np.repeat(indices, count_in_table)

    def get_random_context(self, window_size):
        while True:

            idx = random.randint(window_size, len(self._tokens) - window_size - 1)
            center_word = self._tokens[idx]
            if center_word != 0:
                break
        context = list(self._tokens[idx - window_size: idx]) + list(self._tokens[idx + 1: idx + window_size + 1])

        return center_word, context

    def sample_token_idx(self):
        ids = random.randint(0, len(self._sample_table) - 1)
        return self._sample_table[ids]
        # return np.random.choice(self._sample_table)

# get nearest neighbor of a target word
def get_nearest_neighbor(targer_word, word_vectors, word2Ind, id2word, topk=10):
    if targer_word not in word2Ind:
        print(f"{targer_word} not in dictionary")
        return
    print(f"\n[ {targer_word} ] 的近义词：")
    target_id = word2Ind[targer_word]
    target_vec = word_vectors[target_id]
    distances = np.dot(word_vectors, target_vec) / (
        np.linalg.norm(word_vectors, axis=1) * np.linalg.norm(target_vec) + 1e-9
    )
    nearest_ids = (-distances).argsort()[1: topk + 1]
    for i in nearest_ids:
        print(f"{id2word[i]}: {distances[i]:.4f}")

def save_word_vectors(word_vectors, id2word, file_path):
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(f"{len(word_vectors)} {len(word_vectors[0])}\n")
        for i in range(len(word_vectors)):
            word = id2word[i]
            vector_str = ' '.join([str(x) for x in word_vectors[i]])
            f.write(f"{word} {vector_str}\n")
    print(f"Word vectors saved to {file_path}")

def run_experiment(window_size, dim_vector, iterations, learning_rate, batch_size, negative_samples, min_count, seed, run_tag=None):

    if run_tag is None:
        run_name = f'dim{dim_vector}_ws{window_size}_bs{batch_size}_ns{negative_samples}_lr{learning_rate}_it{iterations}'
    dataset = Dataset(LEMMA_PATH, window_size=window_size)

    word2Ind = dataset._word2id

    x = np.random.randn(VOCABULARY_SIZE*2, dim_vector) * 0.1

    log_dir = Path("logs") / run_name
    print(f"Logging to {log_dir}")

    torch.manual_seed(seed)
    random.seed(seed)
    np.random.seed(seed)
    writer = SummaryWriter(log_dir)

    current_lr, loss, acc = learning_rate, 0.0, 0.0
    for i in range(iterations):
        current_lr = learning_rate * (1 - i / iterations)
        loss, grad, acc = sgd_wrapper(
            skipgram, word2Ind, x, dataset, window_size, batch_size, negative_samples, neg_sampling
        )
        x -= current_lr * grad

        if (i + 1) % 100 == 0:
            print(f"迭代次数：{i+1}，平均损失：{loss:.4f}，准确率：{acc:.4f}")
            writer.add_scalar("Train/Loss", loss, i + 1)
            writer.add_scalar("Train/Accuracy", acc, i + 1)
            writer.add_scalar("Train/Learning_Rate", current_lr, i + 1)
    writer.add_hparams(
        hparam_dict={
            "window_size": window_size,
            "dim_vector": dim_vector,
            "iterations": iterations,
            "learning_rate": learning_rate,
            "batch_size": batch_size,
            "negative_samples": negative_samples,
            "min_count": min_count,
            "seed": seed,
        },
        metric_dict={
            "final_loss": loss,
            "final_accuracy": acc,
        },
        run_name=run_name
    )

    writer.close()

    '''
    function_to_optimize = lambda vec: sgd_wrapper(
        skipgram, word2Ind, vec, dataset, 5, neg_sampling
    )
    '''
    
    # final_params, loss = sgd(function_to_optimize, x, 0.1, 8000)
    # word_vectors = final_params[:VOCABULARY_SIZE * dimVec].reshape((VOCABULARY_SIZE, dimVec))
    word_vectors = x[:VOCABULARY_SIZE]
    save_word_vectors(word_vectors, dataset._id2word, Path("word_vectors") / f"{run_name}.txt")

    test_word = ['god', 'know', 'experience']
    for w in test_word:
        get_nearest_neighbor(w, word_vectors, word2Ind, dataset._id2word)

@click.group()
def cli():
    pass

@cli.command()
@click.option('-ws', '--window_size', default=5, help='Context window size')
@click.option('-dv', '--dim_vector', default=100, help='Dimension of word vector')
@click.option('-it', '--iterations', default=8000, help='Number of iterations')
@click.option('-lr', '--learning_rate', default=0.1, help='Learning rate')
@click.option('-bs', '--batch_size', default=50, help='Batch size')
@click.option('-ns', '--negative_samples', default=10, help='Number of negative samples')
@click.option('-mc', '--min_count', default=5, help='Minimum word count threshold')
@click.option('-s', '--seed', default=42, help='Random seed')
def train(window_size, dim_vector, iterations, learning_rate, batch_size, negative_samples, min_count, seed):
    run_experiment(window_size, dim_vector, iterations, learning_rate, batch_size, negative_samples, min_count, seed)

@cli.command(help="自动运行多组设置好超参数的实验")
@click.option('-s', '--seed', default=42, help='Random seed')
def search(seed):
    dim_vectors = [50, 100, 200]
    learning_rates = [0.05, 0.1]
    window_size = [3, 5] 
    negative_samples = [5, 10]
    fixed_params = {
        'batch_size': 50,
        'min_count': 5,
        'seed': seed,
        'iterations': 8000,
    }
    combinations = itertools.product(dim_vectors, learning_rates, window_size, negative_samples)
    for dv, lr, wz, ns in combinations:
        run_experiment(
            dim_vector=dv,
            learning_rate=lr,
            window_size=wz,
            negative_samples=ns,
            **fixed_params
        )

if __name__ == "__main__":
    cli()