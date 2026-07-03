import numpy as np

# In-memory mock bounded by max_size
MAX_VECTORS = 1000
vectors = []
labels = []

def cosine(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def find_similar(vec, threshold=0.9):
    if not vec or not vectors:
        return None
    try:
        vec_np = np.array(vec)
        for i, v in enumerate(vectors):
            if cosine(vec_np, v) > threshold:
                return labels[i]
    except Exception:
        pass
    return None

def store_vector(vec, label):
    if not vec:
        return
    if len(vectors) >= MAX_VECTORS:
        vectors.pop(0)
        labels.pop(0)
    try:
        vectors.append(np.array(vec))
        labels.append(label)
    except Exception:
        pass
