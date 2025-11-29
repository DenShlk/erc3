
# let's fix OpenAI parsing

import re
from pydantic import ValidationError
from openai.lib._parsing import _completions as _parsing_completions

_original_model_parse_json = _parsing_completions.model_parse_json

def tolerant_model_parse_json(model_cls, data: str):
    try:
        return _original_model_parse_json(model_cls, data)
    except ValidationError as e:
        # impossible for valid JSON, but OpenAI can surprise!
        pattern = r'\}\n+\{'
        parts = re.split(pattern, data)

        if len(parts)>1:
            print(f"Gotcha!\nSTART\n{data}\nEND\n")
            return _original_model_parse_json(model_cls, parts[0]+"}")

        raise

def fix_openai() -> None:
    _parsing_completions.model_parse_json = tolerant_model_parse_json
