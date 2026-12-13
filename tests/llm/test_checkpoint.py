import pytest
import torch
from llm.checkpoint.checkpoint_manager import load_checkpoint, save_random_checkpoint
from llm.config.gpt_config import GPTConfig
from llm.model.gpt_model import GPTModel
from llm.specialization.model_factory import create_specialization
from llm.tokenizer.tokenizer_utils import GPTTokenizer


def test_restore_and_copy(tmp_path):
    tok = GPTTokenizer()
    cfg = GPTConfig(tok.vocab_size, 4, 4, 1, 1, 0)
    base = GPTModel(cfg).double().eval()
    path = tmp_path / "base" / "model.pth"
    save_random_checkpoint(base, path, tok)
    restored = load_checkpoint(path, tok)
    copy = create_specialization(path, tok)
    assert restored.cfg == cfg and not restored.training
    base_params = dict(base.named_parameters())
    restored_params = dict(restored.named_parameters())
    copy_params = dict(copy.named_parameters())
    assert base_params.keys() == restored_params.keys() == copy_params.keys()
    for name, a in base_params.items():
        b, c = restored_params[name], copy_params[name]
        assert torch.equal(a, b) and torch.equal(b, c)
        assert len({a.data_ptr(), b.data_ptr(), c.data_ptr()}) == 3
    with torch.no_grad():
        copy.out_head.weight.add_(1)
    assert torch.equal(base.out_head.weight, restored.out_head.weight)
    assert not torch.equal(copy.out_head.weight, restored.out_head.weight)
    ids = torch.tensor([[0, 1]])
    torch.testing.assert_close(base(ids), restored(ids))
    data = torch.load(path, weights_only=True)
    assert data["stage"] == "randomly_initialized"
    for key, bad in [("tokenizer", {}), ("config", "{}"), ("state_dict", {})]:
        torch.save({**data, key: bad}, path)
        with pytest.raises(ValueError, match="Incompatible GPT checkpoint"):
            load_checkpoint(path, tok)
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        load_checkpoint(path, tok)
