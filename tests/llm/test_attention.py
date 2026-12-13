import torch
from llm.config.gpt_config import GPTConfig
from llm.model.attention import MultiHeadAttention


def test_heads_match_explicit_independent_calculation():
    cfg = GPTConfig(emb_dim=8, n_heads=2, context_length=6, drop_rate=0)
    att = MultiHeadAttention(cfg)
    x = torch.randn(2, 5, 8)
    q, k, v = [proj(x) for proj in (att.W_query, att.W_key, att.W_value)]
    assert q.shape == k.shape == v.shape == (2, 5, 8)
    expected = []
    for t in range(5):
        heads = []
        for head in range(2):
            sl = slice(head*4, (head+1)*4)
            scores = (q[:, t:t+1, sl] @ k[:, :t+1, sl].transpose(1, 2)) / 2
            heads.append(scores.softmax(-1) @ v[:, :t+1, sl])
        expected.append(torch.cat(heads, dim=-1))
    result = att(x)
    torch.testing.assert_close(result, att.out_proj(torch.cat(expected, dim=1)))
    x[:, 3:] += 10
    torch.testing.assert_close(att(x)[:, :3], result[:, :3])
