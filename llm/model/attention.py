import torch
from torch import nn

from llm.config.gpt_config import GPTConfig


class MultiHeadAttention(nn.Module):
    """Causal self-attention over B batches, T positions and H parallel heads."""
    def __init__(self, cfg: GPTConfig):
        super().__init__()
        d = cfg.emb_dim
        self.num_heads = cfg.n_heads
        self.head_dim = d // cfg.n_heads
        self.W_query = nn.Linear(d, d, bias=cfg.qkv_bias)
        self.W_key = nn.Linear(d, d, bias=cfg.qkv_bias)
        self.W_value = nn.Linear(d, d, bias=cfg.qkv_bias)
        self.out_proj = nn.Linear(d, d)
        self.dropout = nn.Dropout(cfg.drop_rate)
        future = torch.ones(cfg.context_length, cfg.context_length, dtype=torch.bool).triu(1)
        self.register_buffer("mask", future, persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch, length, width = x.shape
        if length > self.mask.size(0):
            raise ValueError("Sequence exceeds attention context length")

        def split_heads(projected):
            # (B,T,D) -> (B,T,H,D/H) -> (B,H,T,D/H)
            return projected.reshape(batch, length, self.num_heads, self.head_dim).transpose(1, 2)

        q = split_heads(self.W_query(x))
        k = split_heads(self.W_key(x))
        v = split_heads(self.W_value(x))
        scores = (q @ k.transpose(-1, -2)) / self.head_dim**0.5  # (B,H,T,T)
        scores = scores.masked_fill(self.mask[:length, :length], -torch.inf)
        weights = self.dropout(torch.softmax(scores, dim=-1))
        context = weights @ v  # (B,H,T,D/H)
        merged = context.transpose(1, 2).reshape(batch, length, width)
        return self.out_proj(merged)
