import torch
from torch import nn

from llm.config.gpt_config import GPTConfig
from llm.model.embeddings import Embeddings
from llm.model.layer_norm import LayerNorm
from llm.model.transformer_block import TransformerBlock


class GPTModel(nn.Module):
    """One randomly initialized decoder for the base and all specializations."""
    def __init__(self, cfg: GPTConfig):
        super().__init__()
        self.cfg = cfg
        self.embeddings = Embeddings(cfg)
        self.trf_blocks = nn.Sequential(*(TransformerBlock(cfg) for _ in range(cfg.n_layers)))
        self.final_norm = LayerNorm(cfg.emb_dim)
        self.out_head = nn.Linear(cfg.emb_dim, cfg.vocab_size, bias=False)

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        hidden = self.trf_blocks(self.embeddings(ids))
        return self.out_head(self.final_norm(hidden))  # raw (B,T,V) logits

    def parameter_stats(self) -> dict[str, int]:
        return {
            "total": sum(p.numel() for p in self.parameters()),
            "trainable": sum(p.numel() for p in self.parameters() if p.requires_grad),
            "bytes": sum(p.numel()*p.element_size() for p in self.parameters()),
        }
