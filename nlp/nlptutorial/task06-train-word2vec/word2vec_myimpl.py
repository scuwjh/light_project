import numpy as np
import random

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def softmax(x):
    e_x = np.exp(x - np.max(x))
    return e_x / e_x.sum(axis=0)

# Naive Softmax loss & gradient function for word2vec models
def naive_softmax(centerWordVec, outsideWordIdx, outsideVectors, dataset):
    y_hat = softmax(np.dot(outsideVectors, centerWordVec))
    loss = -np.log(y_hat[outsideWordIdx])
    y = np.zeros_like(y_hat)
    y[outsideWordIdx] = 1
    gradCenterVec = np.dot(outsideVectors.T, (y_hat - y))
    gradOutsideVecs = np.outer((y_hat - y), centerWordVec)
    return loss, gradCenterVec, gradOutsideVecs

# Get K negative samples
def get_negative_samples(outsideWordIdx, dataset, K):
    negSampleWordIndices = []
    for _ in range(K):
        newidx = dataset.sample_token_idx()
        while newidx == outsideWordIdx:
            newidx = dataset.sample_token_idx()
        negSampleWordIndices.append(newidx)
    return negSampleWordIndices

# Negative sampling loss & gradient function for word2vec models
def neg_sampling(centerWordVec, outsideWordIdx, outsideVectors, dataset, K=10):
    negSampleWordIndices = get_negative_samples(outsideWordIdx, dataset, K)
    # indices = [outsideWordIdx] + negSampleWordIndices

    gradCenterVec = np.zeros_like(centerWordVec)
    gradOutsideVecs = np.zeros_like(outsideVectors)
    loss = 0.0

    correct_count = 0
    total_count = 1 + len(negSampleWordIndices)

    u_o = outsideVectors[outsideWordIdx]
    t_o = sigmoid(np.dot(u_o, centerWordVec))
    
    # positive sample
    if t_o >= 0.5:
        correct_count += 1
    loss -= np.log(t_o)
    gradCenterVec += (t_o - 1) * u_o
    gradOutsideVecs[outsideWordIdx] += (t_o - 1) * centerWordVec
    # negative samples
    for k in negSampleWordIndices:
        u_k = outsideVectors[k]
        t_k = sigmoid(-np.dot(u_k, centerWordVec))
        if t_k >= 0.5:
            correct_count += 1
        loss -= np.log(t_k)
        gradCenterVec += (1 - t_k) * u_k
        gradOutsideVecs[k] += (1 - t_k) * centerWordVec
    acc = correct_count / total_count
    return loss, gradCenterVec, gradOutsideVecs, acc

# Skip-gram model
def skipgram(centerWordIdx, outsideWordIndices, centerWordVectors,
             outsideVectors, dataset, negative_samples_number,
             word2vecLossAndGradient=neg_sampling):
    loss = 0.0
    acc = 0.0
    gradCenterVecs = np.zeros(centerWordVectors.shape)
    gradOutsideVectors = np.zeros(outsideVectors.shape)

    centerWordVec = centerWordVectors[centerWordIdx]

    for outsideWord in outsideWordIndices:
        outsideWordIdx = outsideWord
        c_loss, c_gradCenter, c_gradOutside, c_acc = word2vecLossAndGradient(
            centerWordVec,
            outsideWordIdx,
            outsideVectors,
            dataset,
            negative_samples_number
        )
        loss += c_loss
        acc += c_acc
        gradCenterVecs[centerWordIdx] += c_gradCenter
        gradOutsideVectors += c_gradOutside

    avg_acc = acc / len(outsideWordIndices) if len(outsideWordIndices) > 0 else 0.0
    return loss, gradCenterVecs, gradOutsideVectors, avg_acc

# SGD wrapper function
def sgd_wrapper(word2vecModel, word2Ind, wordVectors, dataset, windowSize, batchsize, negative_samples_number,
                word2vecLossAndGradient=neg_sampling):
    loss = 0.0
    acc = 0.0
    grad = np.zeros_like(wordVectors)
    centerWordVectors = wordVectors[:len(wordVectors)//2,:]
    outsideVectors = wordVectors[len(wordVectors)//2:,:]
    context_processed_count = 0
    for i in range(batchsize):
        windowSize1 = random.randint(1, windowSize)
        centerWord, context = dataset.get_random_context(windowSize1)
        context_processed_count += len(context)
        c_loss, c_gradCenter, c_gradOutside, c_acc = word2vecModel(
            centerWord,
            context,
            centerWordVectors,
            outsideVectors,
            dataset,
            negative_samples_number,
            word2vecLossAndGradient
        )
        loss += c_loss
        acc += c_acc
        grad[:len(wordVectors)//2, :] += c_gradCenter
        grad[len(wordVectors)//2:, :] += c_gradOutside

    if context_processed_count == 0:
        context_processed_count = 1  # Avoid division by zero
    loss /= context_processed_count
    return loss, grad / batchsize, acc / batchsize

# SGD optimization function
def sgd(f, x0, step, iterations, postprocessing=None):
    x = x0
    for i in range(iterations):
        loss, grad = f(x)
        x -= step * grad
        if postprocessing is not None:
            x = postprocessing(x)
        if (i+1) % 100 == 0:
            print("Iteration %d: loss %f" % (i, loss))
    return x, loss