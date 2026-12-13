import torch
from torch import nn


class Embeddings(nn.Module):
    """Map (batch, time) IDs to (batch, time, width) vectors."""
    def __init__(self, cfg):
        super().__init__()
        self.tok_emb = nn.Embedding(cfg.vocab_size, cfg.emb_dim)
        self.pos_emb = nn.Embedding(cfg.context_length, cfg.emb_dim)
        self.drop_emb = nn.Dropout(cfg.drop_rate)

    def forward(self, ids):
        if ids.ndim != 2 or not 1 <= ids.size(1) <= self.pos_emb.num_embeddings:
            raise ValueError("Expected (batch, time) IDs within configured context length")
        positions = torch.arange(ids.size(1), device=ids.device)
        return self.drop_emb(self.tok_emb(ids) + self.pos_emb(positions))
