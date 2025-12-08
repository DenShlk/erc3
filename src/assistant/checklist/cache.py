import hashlib
import json
import logging
from pathlib import Path
from typing import TypeVar, Type

from pydantic import BaseModel

logger = logging.getLogger(__name__)

CACHE_DIR = Path("rule_cache")


def _get_cache_path(llm_config: str, doc_sha1: str, req_name: str) -> tuple[Path, Path]:
    """Get cache file paths for a given LLM config, doc SHA1, and request name."""
    cache_subdir = CACHE_DIR / llm_config / doc_sha1
    cache_subdir.mkdir(parents=True, exist_ok=True)
    
    json_path = cache_subdir / f"{req_name}.json"
    hash_path = cache_subdir / f"{req_name}.hash"
    
    return json_path, hash_path


def _hash_messages(messages: list[dict]) -> str:
    """Compute a stable hash of messages."""
    messages_str = json.dumps(messages, sort_keys=True)
    return hashlib.sha256(messages_str.encode()).hexdigest()


def load_cached_checklist[T: BaseModel](
    llm_config: str,
    doc_sha1: str,
    req_name: str,
    messages: list[dict],
    response_type: type[T],
) -> T | None:
    """Load cached checklist if available and hash matches."""
    json_path, hash_path = _get_cache_path(llm_config, doc_sha1, req_name)
    
    if not json_path.exists() or not hash_path.exists():
        return None
    
    current_hash = _hash_messages(messages + [response_type.model_json_schema()])
    
    stored_hash = hash_path.read_text(encoding='utf-8').strip()
    if stored_hash != current_hash:
        logger.warning(f"Cache hash mismatch for {req_name}, recomputing")
        return None
    
    cached_data = json.loads(json_path.read_text(encoding='utf-8'))
    logger.info(f"Loading cached checklist for {req_name}")
    return response_type.model_validate(cached_data)


def save_cached_checklist(
    llm_config: str,
    doc_sha1: str,
    req_name: str,
    messages: list[dict],
    response: BaseModel,
) -> None:
    """Save checklist to cache."""
    json_path, hash_path = _get_cache_path(llm_config, doc_sha1, req_name)
    
    current_hash = _hash_messages(messages + [response.model_json_schema()])
    hash_path.write_text(current_hash, encoding='utf-8')
    json_path.write_text(response.model_dump_json(indent=2), encoding='utf-8')
    logger.info(f"Cached checklist for {req_name}")

