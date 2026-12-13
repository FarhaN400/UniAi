import warnings

import torch


def select_device(requested: str = "auto") -> torch.device:
    """Prefer CUDA, then Metal, then CPU, or request a specific backend."""
    available = {"cuda": torch.cuda.is_available(), "mps": torch.backends.mps.is_available(),
                 "cpu": True}
    if requested == "auto":
        requested = next(name for name, ready in available.items() if ready)
    if requested not in available:
        raise ValueError("Expected auto, cpu, cuda or mps")
    if not available[requested]:
        warnings.warn(f"{requested} unavailable, using CPU", stacklevel=2)
        requested = "cpu"
    return torch.device(requested)
