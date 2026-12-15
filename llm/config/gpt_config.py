"""Validated architecture profiles from chapter 4 and UniAI."""
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GPTConfig:
    vocab_size: int = 50257
    context_length: int = 512
    emb_dim: int = 256
    n_heads: int = 4
    n_layers: int = 4
    drop_rate: float = 0.1
    qkv_bias: bool = False

    def __post_init__(self):
        for name in ("vocab_size", "context_length", "emb_dim", "n_heads", "n_layers"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.emb_dim % self.n_heads:
            raise ValueError("emb_dim must be divisible by n_heads")
        if type(self.drop_rate) not in (float, int) or not 0 <= self.drop_rate < 1:
            raise ValueError("drop_rate must be in [0, 1)")
        if type(self.qkv_bias) is not bool:
            raise ValueError("qkv_bias must be boolean")

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, source: str):
        fields = json.loads(source)
        if not isinstance(fields, dict) or fields.keys() != cls.__dataclass_fields__.keys():
            raise ValueError("Expected all seven GPT configuration fields")
        return cls(**fields)

    def parameter_count(self) -> int:
        """Count independent embeddings, block weights and biases, and final norm."""
        d = self.emb_dim
        block = 12 * d**2 + (10 + 3 * self.qkv_bias) * d
        return (2*self.vocab_size + self.context_length + 2)*d + self.n_layers*block


UNIAI_SMALL = GPTConfig()
# Notice extraction needs substantially more source context than the original
# 512-token language-model experiments. Keep the original profile unchanged
# for reproducibility and use this profile for the task-specific checkpoint.
NOTICE_CONTEXT_LENGTH = 4096
UNIAI_NOTICE = GPTConfig(context_length=NOTICE_CONTEXT_LENGTH)
GPT_CONFIG_124M = GPTConfig(context_length=1024, emb_dim=768, n_heads=12, n_layers=12)
