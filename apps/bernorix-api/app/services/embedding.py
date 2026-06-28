import hashlib
from typing import List, Sequence, Union

import numpy as np
from chromadb.api.types import EmbeddingFunction


class NGramEmbeddingFunction(EmbeddingFunction):
    """Lightweight embedding function using character n-gram hashing.

    No model downloads required. Produces fixed-length embeddings
    via feature hashing of character n-grams. Suitable for small
    academic paper retrieval.
    """

    def __init__(self, ngram_range: tuple = (2, 4), dim: int = 256) -> None:
        self.ngram_range = ngram_range
        self.dim = dim

    def __call__(self, texts: Sequence[str]) -> List[Sequence[float]]:
        embeddings = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            for n in range(self.ngram_range[0], self.ngram_range[1] + 1):
                for i in range(len(text) - n + 1):
                    gram = text[i : i + n]
                    h = hashlib.md5(gram.encode()).digest()
                    idx = int.from_bytes(h[:4], "little") % self.dim
                    sign = 1 if (h[4] & 1) == 0 else -1
                    vec[idx] += sign
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
            embeddings.append(vec.tolist())
        return embeddings
