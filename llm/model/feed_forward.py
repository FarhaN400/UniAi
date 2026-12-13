from torch import nn
from llm.model.activation import GELU


class FeedForward(nn.Module):
    """Expand each token to 4D features, apply GELU and project back to D."""
    def __init__(self, cfg):
        super().__init__()
        d = cfg.emb_dim
        self.layers = nn.Sequential(nn.Linear(d, 4*d), GELU(), nn.Linear(4*d, d))

    def forward(self, x):
        return self.layers(x)
