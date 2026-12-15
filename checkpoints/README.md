# Checkpoints — UniAI custom GPT research

The current retained model is `best_model.pth`. It is the science-mix checkpoint with the lowest comparable WikiText-2 validation loss, 5.41310. Older experiment weights and downloaded datasets are removed from this working copy to keep inference lightweight. The numbered notebooks preserve the experiment code and recorded results.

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

## Export notice extraction data

The MongoDB notice collection can be exported into completion examples for the
custom GPT. The exporter reads `raw_text` and `structured_data` from processed
records, strips MongoDB metadata and rejects records with incomplete labels.
It writes deterministic train and validation JSONL files and never updates
MongoDB:

```bash
MONGO_URI='your-development-uri' \
python -m llm.scripts.export_notice_finetune_data \
  --output datasets/notice_finetune.train.jsonl \
  --validation-output datasets/notice_finetune.validation.jsonl \
  --chunk-long \
  --context-length 4096
```

Each JSONL row contains `prompt`, `completion` and combined `text` fields. The
target is the canonical notice JSON object followed by `<|endoftext|>`. Use a
development database and review the generated records before training. The
small GPT checkpoint has a 512-token context window, so long notices need a
separate truncation/chunking or longer-context training decision; the exporter
does not silently truncate them. With `--chunk-long`, over-context notices are
replaced by Module 2's aligned chunk texts and per-chunk structured labels;
the document-level merge remains the existing deterministic merge step.

For notice extraction, use the 4,096-token task profile. It is intentionally
separate from `UNIAI_SMALL` so the original research experiments remain
reproducible. Extend the retained pretrained checkpoint into a new artifact:

```bash
python -m llm.scripts.extend_checkpoint_context \
  --source checkpoints/best_model.pth \
  --output checkpoints/notice_extraction_4k.pth \
  --context-length 4096
```

The command preserves the source checkpoint and interpolates its learned
position embeddings to the longer context. The longest notices still require
chunking or a separate long-document strategy.

## Notice fine-tuning

The safe exported set currently contains 209 training and 42 validation
examples. Fine-tuning masks the prompt loss and trains only on structured JSON
completion tokens:

```bash
python -m llm.scripts.finetune_notice_extractor \
  --base-checkpoint checkpoints/notice_extraction_4k.pth \
  --output-dir checkpoints/notice-extraction-4k \
  --epochs 3
```

The run directory contains `best_model.pth`, resumable `latest.pth` and
`metrics.json`. The completed run reached validation completion loss 4.77795;
use `best_model.pth` for inference.
