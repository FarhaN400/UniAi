# UniAI GPT foundation

A decoder-only GPT predicts the next token at every input position. Let B be batch size, T the current token count, C the context limit, V the vocabulary size, D the embedding width, H the number of heads and d = D/H.

```mermaid
flowchart TD
  A["UTF-8 text"] --> B["GPT-2 BPE IDs (B,T)"]
  B --> C["Token + learned position embeddings, dropout"]
  C --> X["Block input x (B,T,D)"]
  X --> N["LayerNorm → causal multi-head attention → dropout"]
  X --> Y["Residual sum y"]
  N --> Y
  Y --> F["LayerNorm → feed-forward network → dropout"]
  Y --> Z["Residual sum z"]
  F --> Z
  Z --> R["Repeat for configured block count"]
  R --> L["Final LayerNorm → linear output (B,T,V)"]
```

**Inputs.** GPT-2 byte-pair encoding represents text with 50,257 IDs including EOT 50,256. Join local documents with EOT. A window may span the marker, which signals the boundary to the model. Assign whole documents to splits first when validating on held-out documents. For one continuous source use `split_text` before encoding either part. A window starting at s uses tokens [s,s+T) as input and [s+1,s+T+1) as targets. Stride controls successive starts. Incomplete windows are discarded.

**Embeddings.** For token i at position t, the input vector is token_table[i] + position_table[t]. Tables have shapes (V,D) and (C,D). Broadcasting adds the same positions to each batch item, then embedding dropout is applied.

**Attention.** Three independent linear projections produce Q, K and V tensors of shape (B,T,D). Reshape each to (B,T,H,d) and transpose to (B,H,T,d). Each head forms scores S = QKᵀ/√d of shape (B,H,T,T). Entries above the diagonal become negative infinity before row-wise softmax, giving future positions zero probability. Apply dropout to the weights and multiply by the values to produce (B,H,T,d). Transpose and concatenate into (B,T,D), then apply a learned D-by-D output projection.

**Transformer block.** LayerNorm standardizes each token over its D features with population variance. Its output is γ(x−μ)/√(σ²+10⁻⁵)+β. The first residual sum is y = x + dropout(attention(norm₁(x))). The second is z = y + dropout(FF(norm₂(y))). FF applies a D→4D linear map, GELU, and a 4D→D projection independently at each position. GELU(x) ≈ 0.5x[1+tanh(√(2/π)(x+0.044715x³))]. Residual addition supplies an identity term in the derivative, so gradients can reach earlier layers directly.

**Readout.** After the last block, final LayerNorm and a bias-free D→V projection produce raw logits for cross-entropy. Input embeddings and output weights occupy separate storage. PyTorch initializes embeddings and linear layers with their native defaults. Normalization starts with unit scale and zero shift.

| Profile | V | C | D | H | Layers | Dropout | QKV bias | Parameters |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| UniAI small | 50,257 | 512 | 256 | 4 | 4 | 0.1 | False | 29,019,136 |
| Chapter 4 reference | 50,257 | 1,024 | 768 | 12 | 12 | 0.1 | False | 163,009,536 |

The book names the profile GPT_CONFIG_124M. Its implemented independent output matrix accounts for the larger parameter total. With QKV bias disabled each block contributes 12D²+10D parameters. Add 3D per block with QKV bias enabled. The two vocabulary matrices, positional table and final norm contribute (2V+C+2)D. Parameter storage excludes activations, buffers and gradients.

**Inference.** Keep the most recent C tokens, recompute positions from zero, and select the last logit vector. Temperature zero takes its argmax. A positive temperature samples from softmax(logits/temperature). Optional top-k masks scores below the kth score before selection. Append and repeat up to the token budget. A sampled EOT stops a single prompt before appending the marker. Batched equal-length prompts support a fixed budget. Generation disables dropout and gradients. Random continuations demonstrate the mechanics only.

**Persistence and specialization.** A checkpoint bundles the state dictionary with configuration JSON, tokenizer metadata and lifecycle stage. Loading checks metadata, builds the specified architecture, restores its parameters and selects evaluation mode. Each factory call creates an independent model. The future document structurer, query interpreter and grounded answer generator will start from one common pretrained checkpoint.
