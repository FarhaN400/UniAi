"""Portable state-dictionary bundles for the UniAI GPT."""
import os
import pickle
from dataclasses import replace
from pathlib import Path
from typing import Union
from tempfile import NamedTemporaryFile

import torch

from llm.config.gpt_config import GPTConfig
from llm.model.gpt_model import GPTModel
from llm.tokenizer.tokenizer_utils import GPTTokenizer
from llm.utils.device import select_device


def _save_bundle(bundle: dict, path: Union[str, Path]) -> None:
    """Atomically publish one checkpoint bundle."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        torch.save(bundle, temp_path)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def save_random_checkpoint(model: GPTModel, path: Union[str, Path], tokenizer: GPTTokenizer) -> None:
    """Save an untrained model. Publish config, metadata and weights together."""
    if model.cfg.vocab_size != tokenizer.vocab_size:
        raise ValueError("Tokenizer vocabulary incompatible with model")
    bundle = dict(format_version=1, stage="randomly_initialized", config=model.cfg.to_json(),
                  tokenizer=tokenizer.metadata(), state_dict=model.state_dict())
    _save_bundle(bundle, path)


def extend_checkpoint_context(source: Union[str, Path], output: Union[str, Path],
                             tokenizer: GPTTokenizer, context_length: int) -> GPTConfig:
    """Create a longer-context copy while retaining the source model weights.

    The learned absolute position table is linearly interpolated to the new
    length. Token embeddings, transformer weights and the output head are
    copied exactly. The source checkpoint is never modified.
    """
    if type(context_length) is not int or context_length < 1:
        raise ValueError("context_length must be a positive integer")
    try:
        data = torch.load(source, map_location="cpu", weights_only=True)
        if data["format_version"] != 1 or data["stage"] not in (
                "randomly_initialized", "pretrained", "fine_tuned"):
            raise ValueError("Unknown checkpoint version or stage")
        if data["tokenizer"] != tokenizer.metadata():
            raise ValueError("Incompatible tokenizer")
        source_cfg = GPTConfig.from_json(data["config"])
        if context_length <= source_cfg.context_length:
            raise ValueError(
                f"new context_length must exceed {source_cfg.context_length}"
            )
        source_state = data["state_dict"]
        position_key = "embeddings.pos_emb.weight"
        if position_key not in source_state:
            raise ValueError("Checkpoint has no learned position embedding")

        target_cfg = replace(source_cfg, context_length=context_length)
        target_model = GPTModel(target_cfg)
        target_state = target_model.state_dict()
        for name, source_tensor in source_state.items():
            if name == position_key:
                continue
            if name not in target_state or target_state[name].shape != source_tensor.shape:
                raise ValueError(f"Cannot resize checkpoint tensor {name}")
            target_state[name].copy_(source_tensor)

        old_positions = source_state[position_key]
        new_positions = torch.nn.functional.interpolate(
            old_positions.detach().float().transpose(0, 1).unsqueeze(0),
            size=context_length, mode="linear", align_corners=True,
        ).squeeze(0).transpose(0, 1).to(dtype=old_positions.dtype)
        target_state[position_key].copy_(new_positions)
        target_model.load_state_dict(target_state, strict=True)
        bundle = dict(
            format_version=1,
            stage=data["stage"],
            config=target_cfg.to_json(),
            tokenizer=data["tokenizer"],
            state_dict=target_model.state_dict(),
            context_extension=dict(
                source_context_length=source_cfg.context_length,
                target_context_length=context_length,
            ),
        )
        _save_bundle(bundle, output)
        return target_cfg
    except (KeyError, TypeError, ValueError, RuntimeError, EOFError, IndexError,
            pickle.UnpicklingError) as error:
        raise ValueError(f"Could not extend GPT checkpoint at {source}: {error}") from error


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
