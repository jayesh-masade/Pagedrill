"""Local embedding models served under OpenAI-style model names.

Both models produce vectors of the same dimension but live in unrelated vector
spaces. Model files are baked into the image at build time (see Dockerfile).
"""
import os
import threading

EMBEDDING_DIM = 384
MODELS = {
    "embed-english-small-v1": "BAAI/bge-small-en-v1.5",
    "embed-english-small-v2": "ibm-granite/granite-embedding-small-english-r2",
}
CACHE_DIR = os.environ.get("MOCKLLM_MODEL_DIR", "/models")

_loaded: dict[str, object] = {}
_lock = threading.Lock()


def _load(name: str, *, local_only: bool = True):
    with _lock:
        if name not in _loaded:
            from fastembed import TextEmbedding

            _loaded[name] = TextEmbedding(
                MODELS[name], cache_dir=CACHE_DIR, threads=2, local_files_only=local_only
            )
        return _loaded[name]


def embed(name: str, texts: list[str]) -> list[list[float]]:
    model = _load(name)
    with _lock:  # one inference at a time keeps results independent of concurrency
        return [vector.tolist() for vector in model.embed(texts, batch_size=32)]


def preload(*, download: bool = False) -> None:
    """Load every model and check they agree on the output dimension."""
    for name in MODELS:
        _load(name, local_only=not download)
        dim = len(embed(name, ["dimension check"])[0])
        if dim != EMBEDDING_DIM:
            raise RuntimeError(f"{name} produced {dim}-d vectors, expected {EMBEDDING_DIM}")


if __name__ == "__main__":
    preload(download=True)
    print(f"embedding models ready: {', '.join(MODELS)} ({EMBEDDING_DIM}-d)")
