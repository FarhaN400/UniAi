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

    def forward(self, ids: torch.Tensor,
                output_positions: torch.Tensor | None = None) -> torch.Tensor:
        hidden = self.trf_blocks(self.embeddings(ids))
        hidden = self.final_norm(hidden)
        if output_positions is not None:
            if output_positions.ndim != 1 or output_positions.numel() < 1:
                raise ValueError("output_positions must be a non-empty 1D tensor")
            if (output_positions.min().item() < 0
                    or output_positions.max().item() >= hidden.size(1)):
                raise ValueError("output_positions contains an out-of-range position")
            hidden = hidden.index_select(1, output_positions.to(hidden.device))
        return self.out_head(hidden)  # raw (B,T,V) logits

    def parameter_stats(self) -> dict[str, int]:
        return {
            "total": sum(p.numel() for p in self.parameters()),
            "trainable": sum(p.numel() for p in self.parameters() if p.requires_grad),
            "bytes": sum(p.numel()*p.element_size() for p in self.parameters()),
        }
