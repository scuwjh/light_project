import gensim.downloader as api

print("Loading Word2Vec model...")
glove_model = api.load("glove-wiki-gigaword-100")
print(f"Glove model vocab size: {len(glove_model.index_to_key)}")