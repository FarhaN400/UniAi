import math
from typing import Optional

import torch

from llm.model.gpt_model import GPTModel
from llm.tokenizer.tokenizer_utils import GPTTokenizer


@torch.no_grad()
def generate(model: GPTModel, idx: torch.Tensor, max_new_tokens: int, *,
             temperature: float = 0.0, top_k: Optional[int] = None,
             eos_id: Optional[int] = None) -> torch.Tensor:
    """Append tokens. Single-prompt early stopping excludes the sampled EOT."""
    cfg = model.cfg
    if idx.ndim != 2 or min(idx.shape) < 1:
        raise ValueError("Supply at least one prompt token per sequence")
    if max_new_tokens < 0 or not math.isfinite(temperature) or temperature < 0:
        raise ValueError("Expected nonnegative token budget and finite nonnegative temperature")
    if top_k is not None and not 1 <= top_k <= cfg.vocab_size:
        raise ValueError("top_k must be within the vocabulary")
    if eos_id is not None and (idx.size(0) != 1 or not 0 <= eos_id < cfg.vocab_size):
        raise ValueError("EOT stopping requires one prompt and a valid vocabulary ID")
    idx = idx.to(next(model.parameters()).device)
    previous_mode = model.training
    model.eval()
    try:
        for _ in range(max_new_tokens):
            scores = model(idx[:, -cfg.context_length:])[:, -1, :]
            if top_k is not None:
                threshold = scores.topk(top_k, dim=-1).values[:, -1:]
                scores = scores.masked_fill(scores < threshold, -torch.inf)
            if temperature == 0:
                token = scores.argmax(dim=-1, keepdim=True)
            else:
                # Centering leaves softmax unchanged and avoids positive overflow.
                scores = (scores - scores.amax(dim=-1, keepdim=True)) / temperature
                token = torch.multinomial(scores.softmax(dim=-1), 1)
            if eos_id is not None and token.item() == eos_id:
                break
            idx = torch.cat((idx, token), dim=1)
    finally:
        model.train(previous_mode)
    return idx


def generate_text(model: GPTModel, tokenizer: GPTTokenizer, prompt: str,
                  max_new_tokens: int = 16, **sampling) -> str:
    """Encode one prompt, generate, then decode the entire sequence."""
    if model.cfg.vocab_size != tokenizer.vocab_size:
        raise ValueError("Tokenizer and model vocabularies differ")
    ids = tokenizer.text_to_token_ids(prompt)
    result = generate(model, ids, max_new_tokens, eos_id=tokenizer.eot_id, **sampling)
    return tokenizer.token_ids_to_text(result)
