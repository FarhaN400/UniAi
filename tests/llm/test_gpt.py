import pytest
import torch
import torch.nn.functional as F

from llm.config.gpt_config import GPTConfig
from llm.model.gpt_model import GPTModel
from llm.utils.device import select_device
from llm.utils.seed import set_seed


@pytest.mark.parametrize("device", ["cpu",
    pytest.param("cuda", marks=pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA unavailable")),
    pytest.param("mps", marks=pytest.mark.skipif(not torch.backends.mps.is_available(), reason="MPS unavailable"))])
@pytest.mark.parametrize("bias", [False, True])
def test_forward_backward(device, bias):
    set_seed(10)
    cfg = GPTConfig(17, 5, 8, 2, 2, 0, bias)
    model = GPTModel(cfg).to(select_device(device))
    ids = torch.randint(0, 17, (2, 5), device=device)
    emb = model.embeddings
    torch.testing.assert_close(emb(ids), emb.tok_emb(ids) + emb.pos_emb.weight)
    assert emb.tok_emb.weight.data_ptr() != model.out_head.weight.data_ptr()
    logits = model(ids)
    assert logits.shape == (2, 5, 17)
    stats = model.parameter_stats()
    assert stats["trainable"] == stats["total"] == cfg.parameter_count()
    assert stats["bytes"] == stats["total"]*4
    F.cross_entropy(logits[:, :-1].reshape(-1, 17), ids[:, 1:].reshape(-1)).backward()
    assert all(p.grad is not None and p.grad.isfinite().all() for p in model.parameters())
    with pytest.raises(ValueError, match="context"):
        model(torch.cat([ids, ids], dim=1))


def test_forward_can_return_only_selected_output_positions():
    model = GPTModel(GPTConfig(13, 6, 8, 2, 1, 0)).eval()
    ids = torch.tensor([[0, 1, 2, 3, 4, 5]])
    positions = torch.tensor([3, 5])
    logits = model(ids, output_positions=positions)
    assert logits.shape == (1, 2, 13)
