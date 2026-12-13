# Source map

Sebastian Raschka, *Build a Large Language Model (From Scratch)*, Manning, 2024. Section and listing identifiers below were checked against the supplied PDF. Chapter 1 §§1.3–1.7 describes the progression from a decoder to a pretrained base and downstream models. Paths below are relative to `llm/`.

| File | Symbol | Section | Listing | Concept and adaptation |
|---|---|---|---|---|
| config/gpt_config.py | GPTConfig, GPT_CONFIG_124M, UNIAI_SMALL | 4.1, 4.6 | Unnumbered configuration | Same seven settings. A frozen dataclass adds type checks, a count formula and JSON persistence. Small dimensions are UniAI choices. |
| tokenizer/tokenizer_utils.py | GPTTokenizer | 2.3–2.5, 5.1.1 | 5.1 | GPT-2 BPE and batch-axis conversion. The wrapper exposes the encoding metadata for checkpoints. |
| data/text_processor.py | load_text, join_documents, split_text | 2.2, 2.4–2.5, 5.1.3 | 2.1 for reading | UTF-8 local input, EOT document separation and a raw-text split. Callers choose files and split membership. |
| data/dataset.py | GPTDatasetV1 | 2.6 | 2.5 | Shifted windows. Slice a shared token stream on access to avoid storing overlapping copies. |
| data/dataloader.py | create_dataloader | 2.6 | 2.6 | Batch an explicitly supplied split for independent validation. |
| model/embeddings.py | Embeddings | 2.7–2.8, 4.6 | 4.7 | Token lookup, learned absolute positions and dropout grouped for independent testing. |
| model/attention.py | MultiHeadAttention | 3.4–3.6, especially 3.6.2 | 3.3, 3.5 | One split-head implementation incorporates causal masking. A boolean buffer is regenerated on restore because it depends only on context length. |
| model/layer_norm.py | LayerNorm | 4.2 | 4.2 | Population variance and learned affine transform. |
| model/activation.py | GELU | 4.3 | 4.3 | Tanh approximation with a scalar constant for device portability. |
| model/feed_forward.py | FeedForward | 4.3 | 4.4 | Position-wise expansion and contraction. |
| model/transformer_block.py | TransformerBlock | 4.4–4.5 | 4.6 | Two pre-normalized residual branches. |
| model/gpt_model.py | GPTModel, parameter_stats | 4.6 | 4.7 | Independent output matrix and raw logits. Statistics use actual parameter dtypes. |
| generation/generate.py | generate, generate_text | 4.7, 5.1.1, 5.3.1–5.3.3 | 4.8, 5.1, 5.4 | Sliding context, argmax or temperature/top-k, single-prompt EOT. An evaluation-mode guard restores the previous mode. |
| checkpoint/checkpoint_manager.py | save_random_checkpoint, load_checkpoint | 5.4 | Unnumbered example | Strict state-dictionary restore. UniAI bundles metadata with weights for atomic publication and compatibility checks. |
| specialization/model_factory.py | create_specialization | 1.3, 5.4 as background | — | UniAI factory restores fresh parameter storage per call. |
| utils/device.py, utils/seed.py | select_device, set_seed | Project infrastructure | — | Explicit backend selection, fallback and repeatable initialization. |
| scripts/*.py | initialization, inspection, generation entry points | Project infrastructure | — | Command-line access to shared library functions. |

Tokenizer changes require a separately documented vocabulary, EOT and checkpoint compatibility decision before corpus pretraining.
