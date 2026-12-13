import tiktoken
import torch


class GPTTokenizer:
    """GPT-2 byte-pair encoding, including its document boundary marker."""
    def __init__(self):
        self.encoding = tiktoken.get_encoding("gpt2")

    @property
    def vocab_size(self) -> int:
        return self.encoding.n_vocab

    @property
    def eot_id(self) -> int:
        return self.encoding.eot_token

    def encode(self, text: str) -> list[int]:
        return self.encoding.encode(text, allowed_special={"<|endoftext|>"})

    def decode(self, ids: list[int]) -> str:
        return self.encoding.decode(ids)

    def text_to_token_ids(self, text: str) -> torch.Tensor:
        return torch.tensor(self.encode(text), dtype=torch.long).unsqueeze(0)

    def token_ids_to_text(self, ids: torch.Tensor) -> str:
        if ids.ndim == 2 and ids.size(0) == 1:
            ids = ids[0]
        if ids.ndim != 1:
            raise ValueError("Decode one sequence at a time")
        return self.decode(ids.tolist())

    def metadata(self) -> dict:
        return dict(encoding=self.encoding.name, vocab_size=self.vocab_size, eot_id=self.eot_id)
