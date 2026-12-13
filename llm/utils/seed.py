import random

import torch


def set_seed(seed: int = 123) -> None:
    """Seed Python and the PyTorch generators before building the model."""
    random.seed(seed)
    torch.manual_seed(seed)
