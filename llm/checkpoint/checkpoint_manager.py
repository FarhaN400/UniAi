"""Portable state-dictionary bundles for the UniAI GPT."""
import os
import pickle
from pathlib import Path
from typing import Union
from tempfile import NamedTemporaryFile

import torch

from llm.config.gpt_config import GPTConfig
from llm.model.gpt_model import GPTModel
from llm.tokenizer.tokenizer_utils import GPTTokenizer
from llm.utils.device import select_device


def save_random_checkpoint(model: GPTModel, path: Union[str, Path], tokenizer: GPTTokenizer) -> None:
    """Save an untrained model. Publish config, metadata and weights together."""
    if model.cfg.vocab_size != tokenizer.vocab_size:
        raise ValueError("Tokenizer vocabulary incompatible with model")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    bundle = dict(format_version=1, stage="randomly_initialized", config=model.cfg.to_json(),
                  tokenizer=tokenizer.metadata(), state_dict=model.state_dict())
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        torch.save(bundle, temp_path)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def load_checkpoint(path: Union[str, Path], tokenizer: GPTTokenizer, device: str = "cpu") -> GPTModel:
    """Rebuild the configured architecture and load every weight strictly."""
    target = select_device(device)
    try:
        data = torch.load(path, map_location="cpu", weights_only=True)
        if data["format_version"] != 1 or data["stage"] not in (
                "randomly_initialized", "pretrained", "fine_tuned"):
            raise ValueError("Unknown checkpoint version or stage")
        cfg = GPTConfig.from_json(data["config"])
        if data["tokenizer"] != tokenizer.metadata() or cfg.vocab_size != tokenizer.vocab_size:
            raise ValueError("Incompatible tokenizer")
        model = GPTModel(cfg)
        model.load_state_dict(data["state_dict"], strict=True, assign=True)
    except (KeyError, TypeError, ValueError, RuntimeError, EOFError, IndexError,
            pickle.UnpicklingError) as error:
        raise ValueError(f"Incompatible GPT checkpoint at {path}: {error}") from error
    return model.to(target).eval()
