# -*- coding: utf-8 -*-
"""Эмбеддинги + дисковый кэш.

Первый запуск: нужен package sentence-transformers (скачает модель один раз в кэш HF).
Повторные запуски: если все нужные тексты уже в data/interim/emb_cache — модель НЕ грузим.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

MODEL_NAME = "sergeyzh/rubert-tiny-turbo"
CACHE_VERSION = "rubert_tiny_turbo_v1"


def cache_dir(root: Path) -> Path:
    d = root / "data" / "interim" / "emb_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _key(text: str) -> str:
    h = hashlib.sha256()
    h.update(CACHE_VERSION.encode("utf-8"))
    h.update(b"\0")
    h.update(MODEL_NAME.encode("utf-8"))
    h.update(b"\0")
    h.update(text.encode("utf-8"))
    return h.hexdigest()


def _paths(root: Path) -> tuple[Path, Path]:
    base = cache_dir(root)
    return base / f"{CACHE_VERSION}_keys.json", base / f"{CACHE_VERSION}_vectors.npy"


def load_cache(root: Path) -> tuple[dict[str, int], np.ndarray | None]:
    keys_path, vec_path = _paths(root)
    if not keys_path.exists() or not vec_path.exists():
        return {}, None
    keys = json.loads(keys_path.read_text(encoding="utf-8"))
    index = {k: i for i, k in enumerate(keys)}
    vectors = np.load(vec_path)
    return index, vectors


def save_cache(root: Path, index: dict[str, int], vectors: np.ndarray) -> None:
    keys_path, vec_path = _paths(root)
    # восстанавливаем порядок по индексу
    n = vectors.shape[0]
    keys = [""] * n
    for k, i in index.items():
        keys[i] = k
    keys_path.write_text(json.dumps(keys, ensure_ascii=False), encoding="utf-8")
    np.save(vec_path, vectors)
    meta = {
        "model": MODEL_NAME,
        "version": CACHE_VERSION,
        "n": n,
        "dim": int(vectors.shape[1]) if n else None,
        "note": "Повторный Run не требует sentence-transformers, если все тексты уже в кэше.",
    }
    (cache_dir(root) / f"{CACHE_VERSION}_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _load_model():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as e:
        raise ImportError(
            "Для первого расчёта эмбеддингов установите один раз:\n"
            "  pip install sentence-transformers\n"
            "Модель скачается в кэш HuggingFace. Дальше при наличии emb_cache пакет не обязателен."
        ) from e
    return SentenceTransformer(MODEL_NAME)


def encode_texts(texts: list[str], root: Path, batch_size: int = 64) -> np.ndarray:
    """Вернуть L2-нормализованные векторы shape (n, dim). Кэш на диск."""
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)

    index, vectors = load_cache(root)
    keys = [_key(t) for t in texts]
    missing_pos = [i for i, k in enumerate(keys) if k not in index]

    if missing_pos:
        model = _load_model()
        missing_texts = [texts[i] for i in missing_pos]
        print(f"эмбеддинги: считаем {len(missing_texts)} новых, в кэше уже {len(index)}", flush=True)
        new_vecs = model.encode(
            missing_texts,
            batch_size=batch_size,
            show_progress_bar=len(missing_texts) > 100,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

        if vectors is None or len(index) == 0:
            vectors = new_vecs
            index = {keys[missing_pos[j]]: j for j in range(len(missing_pos))}
        else:
            base = vectors.shape[0]
            vectors = np.vstack([vectors, new_vecs])
            for j, pos in enumerate(missing_pos):
                index[keys[pos]] = base + j
        save_cache(root, index, vectors)
        print(f"эмбеддинги: кэш обновлён → {vectors.shape[0]} шт.", flush=True)
    else:
        print(f"эмбеддинги: всё из кэша ({len(texts)} шт.), модель не грузим", flush=True)

    assert vectors is not None
    rows = np.stack([vectors[index[k]] for k in keys], axis=0)
    return rows


def cosine_one_to_many(query: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """query (d,), matrix (n, d) — оба L2-норм → косинус = dot."""
    if matrix.size == 0:
        return np.zeros(0, dtype=np.float32)
    return matrix @ query.astype(np.float32)
