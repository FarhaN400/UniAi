from pathlib import Path
from typing import Union

from llm.checkpoint.checkpoint_manager import load_checkpoint
from llm.model.gpt_model import GPTModel
from llm.tokenizer.tokenizer_utils import GPTTokenizer


def create_specialization(base_checkpoint: Union[str, Path], tokenizer: GPTTokenizer,
                          device: str = "cpu") -> GPTModel:
    """Restore one independent copy on demand for a future specialization."""
    return load_checkpoint(base_checkpoint, tokenizer, device)
