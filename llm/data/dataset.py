import torch
from torch.utils.data import Dataset

from llm.tokenizer.tokenizer_utils import GPTTokenizer


class GPTDatasetV1(Dataset):
    """Store one token stream and slice complete (input, next-token target) windows."""
    def __init__(self, text: str, tokenizer: GPTTokenizer, max_length: int, stride: int):
        if max_length < 1 or stride < 1:
            raise ValueError("max_length and stride must be positive")
        self.tokens = torch.tensor(tokenizer.encode(text), dtype=torch.long)
        self.starts = range(0, len(self.tokens) - max_length, stride)
        self.max_length = max_length

    def __len__(self):
        return len(self.starts)

    def __getitem__(self, index):
        start = self.starts[index]
        end = start + self.max_length
        return self.tokens[start:end], self.tokens[start + 1:end + 1]
