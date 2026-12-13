from torch import nn
from llm.model.attention import MultiHeadAttention
from llm.model.feed_forward import FeedForward
from llm.model.layer_norm import LayerNorm


class TransformerBlock(nn.Module):
    """Pre-normalize each branch. Residual sums preserve a direct gradient path."""
    def __init__(self, cfg):
        super().__init__()
        self.norm1 = LayerNorm(cfg.emb_dim)
        self.att = MultiHeadAttention(cfg)
        self.norm2 = LayerNorm(cfg.emb_dim)
        self.ff = FeedForward(cfg)
        self.drop_shortcut = nn.Dropout(cfg.drop_rate)

    def forward(self, x):
        x = x + self.drop_shortcut(self.att(self.norm1(x)))
        return x + self.drop_shortcut(self.ff(self.norm2(x)))
