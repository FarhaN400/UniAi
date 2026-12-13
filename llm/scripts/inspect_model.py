from llm.config.gpt_config import UNIAI_SMALL
from llm.model.gpt_model import GPTModel


if __name__ == "__main__":
    model = GPTModel(UNIAI_SMALL)
    print(model.cfg.to_json(), model, model.parameter_stats(), sep="\n")
