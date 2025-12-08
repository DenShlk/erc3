import json
import logging
from pathlib import Path

from src.assistant.doc_mapper.doc_map import DocSection

logger = logging.getLogger(__name__)

CACHE_DIR = Path("rule_cache")


def _get_cache_path(llm_config: str, doc_sha1: str) -> Path:
    """Get cache file path for a given LLM config and doc SHA1."""
    cache_subdir = CACHE_DIR / llm_config
    cache_subdir.mkdir(parents=True, exist_ok=True)
    
    json_path = cache_subdir / f"{doc_sha1}.json"
    return json_path


def load_cached_doc_map(
    llm_config: str,
    doc_sha1: str,
) -> dict[str, DocSection] | None:
    """Load cached doc map if available."""
    json_path = _get_cache_path(llm_config, doc_sha1)
    
    if not json_path.exists():
        return None
    
    cached_data = json.loads(json_path.read_text(encoding='utf-8'))
    logger.info(f"Loading cached doc map for {doc_sha1}")
    
    result: dict[str, DocSection] = {}
    for path, doc_data in cached_data.items():
        result[path] = DocSection.model_validate(doc_data)
    return result


def save_cached_doc_map(
    llm_config: str,
    doc_sha1: str,
    doc_map: dict[str, DocSection],
) -> None:
    """Save doc map to cache."""
    json_path = _get_cache_path(llm_config, doc_sha1)
    
    doc_map_dict = {path: doc.model_dump() for path, doc in doc_map.items()}
    json_path.write_text(json.dumps(doc_map_dict, indent=2), encoding='utf-8')
    logger.info(f"Cached doc map for {doc_sha1}")

