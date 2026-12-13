import pytest
from llm.config.gpt_config import GPTConfig, UNIAI_SMALL
from llm.data.dataloader import create_dataloader
from llm.data.dataset import GPTDatasetV1
from llm.data.text_processor import join_documents, load_text, split_text
from llm.tokenizer.tokenizer_utils import GPTTokenizer


@pytest.mark.parametrize("kwargs", [dict(emb_dim=5), dict(n_heads=0), dict(n_layers=-1),
    dict(context_length=False), dict(drop_rate=1), dict(drop_rate=-1), dict(qkv_bias=1)])
def test_invalid_config(kwargs):
    with pytest.raises(ValueError):
        GPTConfig(**kwargs)


def test_tokenizer_and_config():
    tokenizer = GPTTokenizer()
    assert GPTConfig.from_json(UNIAI_SMALL.to_json()) == UNIAI_SMALL
    assert tokenizer.vocab_size == UNIAI_SMALL.vocab_size == 50257
    assert tokenizer.encode("Hello") == [15496]
    assert tokenizer.encode("<|endoftext|>") == [tokenizer.eot_id] == [50256]
    text = "কলকাতা <|endoftext|> MAKAUT"
    assert tokenizer.token_ids_to_text(tokenizer.text_to_token_ids(text)) == text


def test_local_windows(tmp_path):
    path = tmp_path / "sample.txt"
    path.write_text(join_documents([" A"*8, " B"*8]), encoding="utf-8")
    text = load_text(path)
    train, valid = split_text(text)
    assert train + valid == text
    tok = GPTTokenizer()
    tokens = tok.encode(text)
    assert tokens[8] == tok.eot_id
    data = GPTDatasetV1(text, tok, 4, 2)
    assert len(data) == len(range(0, len(tokens)-4, 2))
    for i, (x, y) in enumerate(data):
        assert x.tolist() == tokens[i*2:i*2+4]
        assert y.tolist() == tokens[i*2+1:i*2+5]
    x, y = next(iter(create_dataloader(data, 2, False, False)))
    assert x.shape == y.shape == (2, 4)
    assert len(GPTDatasetV1(" A"*4, tok, 4, 1)) == 0


def test_pre_window_split_keeps_source_ranges_disjoint():
    tok = GPTTokenizer()
    train, valid = split_text(" A"*12 + " B"*12, 0.5)
    train_windows = GPTDatasetV1(train, tok, 4, 1)
    valid_windows = GPTDatasetV1(valid, tok, 4, 1)
    assert len(train_windows) == len(valid_windows) == 8
    assert set(train_windows.tokens.tolist()).isdisjoint(valid_windows.tokens.tolist())
    assert len(create_dataloader(valid_windows, 3, False, True)) == 2
    assert len(create_dataloader(valid_windows, 3, False, False)) == 3
