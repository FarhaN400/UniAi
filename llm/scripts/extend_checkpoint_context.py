"""Create a longer-context copy of an existing UniAI GPT checkpoint."""
import argparse
from pathlib import Path

from llm.checkpoint.checkpoint_manager import extend_checkpoint_context
from llm.tokenizer.tokenizer_utils import GPTTokenizer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--context-length", type=int, default=4096)
    args = parser.parse_args()

    config = extend_checkpoint_context(
        args.source, args.output, GPTTokenizer(), args.context_length
    )
    print(f"Created {args.output} with context_length={config.context_length}")


if __name__ == "__main__":
    main()
