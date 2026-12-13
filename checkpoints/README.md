# UniAI checkpoints

The initialization command writes `base_gpt/model.pth` here. Choose a fresh path for each snapshot. Saving to an existing path replaces it. The bundle contains a PyTorch state dictionary, JSON architecture configuration, tokenizer identity, vocabulary size, EOT ID, format version and lifecycle stage. The current writer labels snapshots `randomly_initialized` and is intended for untrained parameters.

Future pretraining will supply a common pretrained base. Load one independent copy at a time for the document, query and answer tasks. Store their eventual checkpoints separately. Generated files are ignored by Git.
