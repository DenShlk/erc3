import hashlib
import json
import logging
from pathlib import Path
from typing import TypeVar, Type

from pydantic import BaseModel

logger = logging.getLogger(__name__)

CACHE_DIR = Path("rule_cache")

def _get_cache_path(llm_config: str, spec_id: str) -> tuple[Path, Path]:
    """Get cache file paths for a given LLM config and spec_id."""
    cache_subdir = CACHE_DIR / llm_config
    cache_subdir.mkdir(parents=True, exist_ok=True)
    
    json_path = cache_subdir / f"{spec_id}.json"
    hash_path = cache_subdir / f"{spec_id}.hash"
    
    return json_path, hash_path


def _hash_messages(messages: list[dict]) -> str:
    """Compute a stable hash of messages."""
    messages_str = json.dumps(messages, sort_keys=True)
    Path('tmp1.txt').write_text(messages[0]['content'], encoding='utf-8')
    return hashlib.sha256(messages_str.encode()).hexdigest()


def load_cached_response[T: BaseModel](
    llm_config: str,
    spec_id: str,
    messages: list[dict],
    response_type: type[T],
) -> T | None:
    """Load cached response if available and hash matches."""
    json_path, hash_path = _get_cache_path(llm_config, spec_id)
    
    if not json_path.exists() or not hash_path.exists():
        return None
    
    current_hash = _hash_messages(messages)
    
    stored_hash = hash_path.read_text(encoding='utf-8').strip()
    if stored_hash != current_hash:
        logger.warning(f"Cache hash mismatch for {spec_id}, recomputing")
        return None
    
    cached_data = json.loads(json_path.read_text(encoding='utf-8'))
    logger.info(f"Loading cached response for {spec_id}")
    return response_type.model_validate(cached_data)


def save_cached_response(
    llm_config: str,
    spec_id: str,
    messages: list[dict],
    response: BaseModel,
) -> None:
    json_path, hash_path = _get_cache_path(llm_config, spec_id)
    
    current_hash = _hash_messages(messages)
    hash_path.write_text(current_hash, encoding='utf-8')
    json_path.write_text(response.model_dump_json(indent=2), encoding='utf-8')
    logger.info(f"Cached response for {spec_id}")

