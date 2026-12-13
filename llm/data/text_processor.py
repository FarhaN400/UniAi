from pathlib import Path
from typing import Union


def load_text(path: Union[str, Path]) -> str:
    return Path(path).read_text(encoding="utf-8")


def split_text(text: str, train_fraction: float = 0.9) -> tuple[str, str]:
    """Partition characters before tokenization and sliding-window construction."""
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be strictly between zero and one")
    cut = int(len(text) * train_fraction)
    return text[:cut], text[cut:]


def join_documents(documents: list[str]) -> str:
    return "<|endoftext|>".join(documents)
