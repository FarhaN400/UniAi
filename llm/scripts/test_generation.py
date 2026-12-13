"""Generate a short sample with the common base checkpoint."""
import argparse
from llm.checkpoint.checkpoint_manager import load_checkpoint
from llm.generation.generate import generate_text
from llm.tokenizer.tokenizer_utils import GPTTokenizer
from llm.utils.seed import set_seed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", default="checkpoints/base_gpt/model.pth")
    parser.add_argument("--prompt", default="University notice")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--temperature", type=float, default=0)
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--max-new-tokens", type=int, default=12)
    args = parser.parse_args()
    set_seed()
    tok = GPTTokenizer()
    model = load_checkpoint(args.checkpoint, tok, args.device)
    print(generate_text(model, tok, args.prompt, args.max_new_tokens,
                        temperature=args.temperature, top_k=args.top_k))


if __name__ == "__main__":
    main()
