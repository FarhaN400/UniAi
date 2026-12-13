import torch
from llm.config.gpt_config import GPTConfig
from llm.generation.generate import generate
from llm.model.gpt_model import GPTModel


def test_generation_and_cropping():
    cfg = GPTConfig(11, 3, 8, 2, 1, 0.5)
    model = GPTModel(cfg)
    prompt = torch.tensor([[1, 2, 3, 4]])
    model.eval()
    scores = model(prompt[:, -3:])[:, -1]
    greedy = scores.argmax().item()
    model.train()
    seen = []
    def inspect(module, inputs):
        seen.append((inputs[0].shape[1], module.training, torch.is_grad_enabled()))
    hook = model.register_forward_pre_hook(inspect)
    result = generate(model, prompt, 4)
    hook.remove()
    assert result.shape == (1, 8) and result[0, 4] == greedy
    assert seen == [(3, False, False)]*4 and model.training
    assert torch.equal(generate(model, prompt, 3, eos_id=greedy), prompt)
    assert generate(model, prompt, 1, temperature=0.7, top_k=1)[0, -1] == greedy
    tokens = generate(model, prompt.expand(32, -1), 1, temperature=1.2, top_k=3)
    assert set(tokens[:, -1].tolist()) <= set(scores.topk(3).indices.flatten().tolist())


def test_temperature_distribution(monkeypatch):
    model = GPTModel(GPTConfig(13, 5, 8, 2, 1, 0)).eval()
    prompt = torch.tensor([[4, 5]])
    with torch.no_grad():
        scores = model(prompt)[:, -1]
    expected = (scores / 0.4).softmax(dim=-1)
    sampled = []

    def inspect_distribution(probs, count):
        sampled.append(probs)
        assert count == 1
        return torch.tensor([[3]])

    monkeypatch.setattr(torch, "multinomial", inspect_distribution)
    assert generate(model, prompt, 1, temperature=0.4).tolist() == [[4, 5, 3]]
    torch.testing.assert_close(sampled[0], expected)
