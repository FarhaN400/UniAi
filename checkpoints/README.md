# Checkpoints — UniAI custom GPT research

[Project overview](../Readme.md#custom-gpt-research) · [Model architecture](../docs/LLM_ARCHITECTURE.md) · [Colab setup](../docs/COLAB_SETUP.md)

This directory documents model-artifact conventions for the independent PyTorch GPT implementation. The deployed RAG chat application uses Groq; these checkpoints are research artifacts, not a production model release.

## Artifact contract

[checkpoint_manager.py](../llm/checkpoint/checkpoint_manager.py) saves a versioned PyTorch state-dictionary bundle. The random initialization writer uses a temporary file and atomic replacement.

| Field | Meaning |
| --- | --- |
| format_version | 1 |
| stage | randomly_initialized, pretrained or fine_tuned (accepted by loader) |
| config | JSON architecture configuration |
| tokenizer | Tokenizer identity and metadata |
| state_dict | Model tensors |

Training notebooks can include additional training state and settings for resuming experiments. The loader uses weights_only=True, reconstructs the architecture, checks tokenizer metadata and vocabulary, loads weights strictly and moves the model into evaluation mode on the chosen device.

## Initialize and inspect

From repository root, Python 3.11 environment:

```bash
python -m pip install -r requirements-llm.txt
python -m llm.scripts.inspect_model
python -m llm.scripts.initialize_model --output checkpoints/base_gpt/model.pth
python -m llm.scripts.test_generation --checkpoint checkpoints/base_gpt/model.pth --prompt "University notice" --max-new-tokens 8
python -m pytest tests/llm -q -rs
```

The initialization command writes random weights, not a trained assistant. Use a fresh output path: existing files may be overwritten. Initial GPT-2 tokenizer setup may download encoding assets; reuse a local TIKTOKEN_CACHE_DIR for offline experiments.

## Pretraining experiments

- [01 · Architecture validation and Alice pilot](../notebooks/01_architecture_and_alice.ipynb) covers architecture and training mechanics.
- [02 · WikiText-2](../notebooks/02_wikitext2.ipynb) establishes the Apple Silicon training and validation baseline.
- [03 · WikiText-103](../notebooks/03_wikitext103.ipynb) continues from the completed WikiText-2 epoch using fresh articles.
- [04 · Wikipedia and science books](../notebooks/04_wikipedia_and_science.ipynb) evaluates the model on Wikipedia and held-out science passages.
- [05 · Simple English Wikipedia](../notebooks/05_simple_english_wikipedia.ipynb) compares 32-token and 128-token windows.

The notebooks define experimental workflows, not evidence that a particular checkpoint is publicly released or production-ready. Preserve dataset split, source/version, tokenizer/config, seeds, training settings, optimizer state and validation measurements alongside each experiment.

Suggested artifact organization: separate base-model experiments, validation reports and eventual task-specific copies (document extraction, query understanding, grounded answer generation). Generated weights, datasets and tokenizer caches are ignored by Git. Only load trusted checkpoints; weights-only loading is a safeguard, not a guarantee of artifact safety.
