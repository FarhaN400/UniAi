"""Prompt-masked fine-tuning for the UniAI official-notice extractor."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import torch
import torch.nn.functional as F

from llm.checkpoint.checkpoint_manager import load_checkpoint
from llm.tokenizer.tokenizer_utils import GPTTokenizer
from llm.utils.device import select_device
from llm.utils.seed import set_seed


def _atomic_save(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        torch.save(payload, temporary_path)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _cpu_value(value):
    if torch.is_tensor(value):
        return value.detach().cpu()
    if isinstance(value, dict):
        return {key: _cpu_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_cpu_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_cpu_value(item) for item in value)
    return value


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_examples(path: Path, tokenizer: GPTTokenizer,
                  context_length: int) -> list[dict[str, Any]]:
    """Load examples and retain only the completion-token supervision map."""
    examples = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        full_tokens = tokenizer.encode(row["text"])
        prompt_tokens = tokenizer.encode(row["prompt"])
        if full_tokens[:len(prompt_tokens)] != prompt_tokens:
            raise ValueError(f"Prompt is not a prefix at {path}:{line_number}")
        if len(full_tokens) > context_length:
            raise ValueError(
                f"Example {row.get('notice_id', line_number)} has {len(full_tokens)} tokens; "
                f"context is {context_length}"
            )
        # The first completion token is predicted from the final prompt token.
        first_output_position = len(prompt_tokens) - 1
        input_tokens = full_tokens[:-1]
        output_tokens = full_tokens[len(prompt_tokens):]
        if first_output_position < 0 or not output_tokens:
            raise ValueError(f"Example {row.get('notice_id', line_number)} has no completion")
        examples.append({
            "notice_id": row.get("notice_id", ""),
            "input": torch.tensor(input_tokens, dtype=torch.long),
            "targets": torch.tensor(output_tokens, dtype=torch.long),
            "positions": torch.arange(
                first_output_position, len(input_tokens), dtype=torch.long
            ),
        })
    if not examples:
        raise ValueError(f"No examples found in {path}")
    return examples


@torch.inference_mode()
def evaluate(model, examples: list[dict[str, Any]], device: torch.device) -> float:
    model.eval()
    loss_sum = 0.0
    token_count = 0
    for example in examples:
        inputs = example["input"].unsqueeze(0).to(device)
        positions = example["positions"].to(device)
        targets = example["targets"].unsqueeze(0).to(device)
        logits = model(inputs, output_positions=positions)
        loss_sum += F.cross_entropy(
            logits.reshape(-1, logits.size(-1)), targets.reshape(-1), reduction="sum"
        ).item()
        token_count += targets.numel()
    score = loss_sum / token_count
    if not math.isfinite(score):
        raise RuntimeError("Nonfinite validation loss")
    return score


def _checkpoint_payload(model, tokenizer, *, metrics, settings, optimizer=None,
                        epoch=0, stage="fine_tuned"):
    payload = dict(
        format_version=1,
        stage=stage,
        config=model.cfg.to_json(),
        tokenizer=tokenizer.metadata(),
        state_dict={name: tensor.detach().cpu() for name, tensor in model.state_dict().items()},
        metrics=metrics,
        settings=settings,
        epoch=epoch,
    )
    if optimizer is not None:
        payload["optimizer"] = _cpu_value(optimizer.state_dict())
    return payload


def train(args: argparse.Namespace) -> dict[str, Any]:
    set_seed(args.seed)
    device = select_device(args.device)
    tokenizer = GPTTokenizer()
    train_path = Path(args.train)
    validation_path = Path(args.validation)
    base_path = Path(args.base_checkpoint)
    output_dir = Path(args.output_dir)

    model = load_checkpoint(base_path, tokenizer, str(device))
    train_examples = load_examples(train_path, tokenizer, model.cfg.context_length)
    validation_examples = load_examples(validation_path, tokenizer, model.cfg.context_length)
    settings = dict(
        base_checkpoint=str(base_path),
        train=str(train_path),
        validation=str(validation_path),
        train_sha256=_hash_file(train_path),
        validation_sha256=_hash_file(validation_path),
        context_length=model.cfg.context_length,
        seed=args.seed,
        epochs=args.epochs,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        gradient_accumulation=args.gradient_accumulation,
        device=str(device),
    )
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )
    latest_path = output_dir / "latest.pth"
    best_path = output_dir / "best_model.pth"
    metrics_path = output_dir / "metrics.json"
    history: list[dict[str, Any]] = []
    start_epoch = 0
    best_validation = math.inf

    if latest_path.exists():
        state = torch.load(latest_path, map_location="cpu", weights_only=True)
        saved_settings = dict(state.get("settings") or {})
        comparable_settings = {key: value for key, value in settings.items() if key != "epochs"}
        saved_comparable = {key: value for key, value in saved_settings.items() if key != "epochs"}
        if saved_comparable != comparable_settings:
            raise ValueError("Existing run settings differ; choose a new output directory")
        model.load_state_dict(state["state_dict"], strict=True)
        optimizer.load_state_dict(state["optimizer"])
        start_epoch = int(state["epoch"])
        history = list(state.get("metrics", {}).get("history", []))
        best_validation = float(state.get("metrics", {}).get("best_validation", math.inf))
        print(f"Resuming after epoch {start_epoch} from {latest_path}", flush=True)
    else:
        initial = evaluate(model, validation_examples, device)
        print(f"Initial validation completion loss: {initial:.4f}", flush=True)

    for epoch in range(start_epoch, args.epochs):
        order = list(range(len(train_examples)))
        random.Random(args.seed + epoch).shuffle(order)
        model.train()
        optimizer.zero_grad(set_to_none=True)
        train_loss_sum = 0.0
        train_tokens = 0
        start = time.monotonic()

        for step, index in enumerate(order, 1):
            example = train_examples[index]
            inputs = example["input"].unsqueeze(0).to(device)
            positions = example["positions"].to(device)
            targets = example["targets"].unsqueeze(0).to(device)
            logits = model(inputs, output_positions=positions)
            loss = F.cross_entropy(
                logits.reshape(-1, logits.size(-1)), targets.reshape(-1)
            )
            value = loss.item()
            if not math.isfinite(value):
                raise RuntimeError("Nonfinite training loss")
            (loss / args.gradient_accumulation).backward()
            train_loss_sum += value * targets.numel()
            train_tokens += targets.numel()

            if step % args.gradient_accumulation == 0 or step == len(order):
                torch.nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)

            if step % args.log_every == 0 or step == len(order):
                print(
                    f"epoch {epoch + 1}/{args.epochs} step {step}/{len(order)} "
                    f"loss {train_loss_sum / train_tokens:.4f} "
                    f"elapsed {time.monotonic() - start:.0f}s",
                    flush=True,
                )

        validation_loss = evaluate(model, validation_examples, device)
        train_loss = train_loss_sum / train_tokens
        record = dict(epoch=epoch + 1, train_loss=train_loss, validation_loss=validation_loss)
        history.append(record)
        is_best = validation_loss < best_validation
        best_validation = min(best_validation, validation_loss)
        metrics = dict(history=history, best_validation=best_validation)
        _atomic_save(
            _checkpoint_payload(
                model, tokenizer, metrics=metrics, settings=settings,
                optimizer=optimizer, epoch=epoch + 1,
            ),
            latest_path,
        )
        if is_best:
            _atomic_save(
                _checkpoint_payload(
                    model, tokenizer, metrics=metrics, settings=settings,
                    epoch=epoch + 1,
                ),
                best_path,
            )
        metrics_path.parent.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
        print(
            f"completed epoch {epoch + 1}: train={train_loss:.4f} "
            f"validation={validation_loss:.4f}", flush=True,
        )

    return dict(output_dir=str(output_dir), epochs_completed=args.epochs,
                best_validation=best_validation, history=history)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", default="datasets/notice_finetune.train.jsonl")
    parser.add_argument("--validation", default="datasets/notice_finetune.validation.jsonl")
    parser.add_argument("--base-checkpoint", default="checkpoints/notice_extraction_4k.pth")
    parser.add_argument("--output-dir", default="checkpoints/notice-extraction-4k")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--gradient-accumulation", type=int, default=4)
    parser.add_argument("--max-grad-norm", type=float, default=1.0)
    parser.add_argument("--log-every", type=int, default=10)
    parser.add_argument("--seed", type=int, default=123)
    return parser.parse_args(argv)


if __name__ == "__main__":
    result = train(parse_args())
    print(json.dumps(result, indent=2))
