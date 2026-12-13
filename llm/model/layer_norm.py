import torch
from torch import nn


class LayerNorm(nn.Module):
    """Standardize each token across features, then learn a scale and shift."""
    def __init__(self, emb_dim):
        super().__init__()
        self.scale = nn.Parameter(torch.ones(emb_dim))
        self.shift = nn.Parameter(torch.zeros(emb_dim))

    def forward(self, x):
        mean = x.mean(dim=-1, keepdim=True)
        variance = x.var(dim=-1, unbiased=False, keepdim=True)
        return self.scale * (x - mean) / (variance + 1e-5).sqrt() + self.shift
