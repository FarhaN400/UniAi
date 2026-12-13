"""Initialize one random UniAI checkpoint from the repository root."""
import argparse
from pathlib import Path
from llm.config.gpt_config import UNIAI_SMALL
from llm.model.gpt_model import GPTModel
from llm.checkpoint.checkpoint_manager import save_random_checkpoint
from llm.tokenizer.tokenizer_utils import GPTTokenizer
from llm.utils.seed import set_seed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/base_gpt/model.pth"))
    parser.add_argument("--seed", type=int, default=123)
    args = parser.parse_args()
    set_seed(args.seed)
    model = GPTModel(UNIAI_SMALL)
    save_random_checkpoint(model, args.output, GPTTokenizer())
    print(args.output, model.parameter_stats())


if __name__ == "__main__":
    main()
