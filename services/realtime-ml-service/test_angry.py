import sys
import numpy as np
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('all-MiniLM-L6-v2')

q = "angry"
chunks = [
    "I am frustrated",
    "I am extremely frustrated",
    "This is unacceptable",
    "I'm very angry about this"
]

q_vec = model.encode(q)
for c in chunks:
    c_vec = model.encode(c)
    cos_sim = np.dot(q_vec, c_vec) / (np.linalg.norm(q_vec) * np.linalg.norm(c_vec))
    l2_dist = np.linalg.norm(q_vec - c_vec)
    os_score = 1.0 / (1.0 + (l2_dist ** 2))
    print(f"Query: '{q}' | Chunk: '{c}'")
    print(f"  Cos Sim:  {cos_sim:.4f}")
    print(f"  OS Score: {os_score:.4f}\n")
