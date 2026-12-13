# Validate UniAI on Google Colab

1. Open Google Colab and open `notebooks/01_architecture_and_alice.ipynb` from GitHub or upload it. Under **Runtime → Change runtime type**, select an available GPU. CPU also works.
2. In an initial setup cell, use `!git clone <your-UniAI-repository-URL> /content/UniAI` with your own repository URL. Alternatively upload and extract the project into `/content/UniAI`. The checkout needs the new `llm`, `tests/llm`, notebook, and LLM requirements files.
3. Run the following in a cell. Adjust the working directory if you used another location.

```python
%cd /content/UniAI
%pip install -r requirements-llm.txt
```

4. For optional persistent validation snapshots, mount Google Drive and set the destination **before** running the notebook. Choose a folder accessible to your account.

```python
from google.colab import drive
import os
drive.mount("/content/drive")
os.environ["UNIAI_CHECKPOINT_DIR"] = "/content/drive/MyDrive/UniAI/checkpoints"
```

5. Run the notebook cells in order. They print Python, PyTorch and CUDA availability, encode a local UTF-8 sample, batch shifted windows, initialize the small GPT, print parameter counts, assert the logits shape, generate four random tokens and compare logits after restoring the checkpoint. The default checkpoint lives in a temporary directory. The first tokenizer call needs network access to cache GPT-2 vocabulary assets.
6. Run `!python -m pytest tests/llm -q -rs` in a cell to exercise the architecture and available hardware. CUDA availability depends on the assigned runtime. Exact results across CPU, MPS and CUDA can differ even with a fixed seed.

The notebook demonstrates forward inference. Corpus selection, optimization and persistent training-state recovery belong to the future pretraining phase.
