import torch
import torch.nn.functional as F
from llm.config.gpt_config import GPTConfig
from llm.model.transformer_block import TransformerBlock


def test_normalization_activation_and_residuals():
    block = TransformerBlock(GPTConfig(emb_dim=8, drop_rate=0))
    x = torch.randn(2, 3, 8, requires_grad=True)
    torch.testing.assert_close(block.norm1(x), F.layer_norm(x, (8,)))
    torch.testing.assert_close(block.ff.layers[1](x), F.gelu(x, approximate="tanh"))
    assert block.ff.layers[0](x).shape == (2, 3, 32)
    y = block(x)
    assert y.shape == x.shape
    y.sum().backward()
    assert all(p.grad is not None for p in block.parameters())
    with torch.no_grad():
        for p in block.parameters():
            p.zero_()
    torch.testing.assert_close(block(x), x)
