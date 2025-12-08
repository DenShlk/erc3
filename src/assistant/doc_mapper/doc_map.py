from typing import Self, Literal

from erc3 import TaskInfo
from pydantic import BaseModel, Field, create_model

from src.llm import LLMClient

SectionTag = Literal['rules', 'security', 'projects', 'people', 'time_logs', 'general_info', 'api']


class ExtractedDocSection(BaseModel):
    header: str = Field(..., description='md or plain text header, any level')
    mega_short_description: str = Field(..., description="describe what's inside in 5 seconds")
    tags: list[SectionTag]
    sub_sections: list[Self] = Field(default_factory=list, description="child sections")


class DocSection(ExtractedDocSection):
    file: str
    section_id: int
    sub_sections: list[Self] = Field(default_factory=list, description="child sections")


def enrich_sections(extracted: ExtractedDocSection, start_idx: int, file: str) -> tuple[DocSection, int]:
    node = DocSection(**{**extracted.model_dump(), 'file': file, 'section_id': start_idx, 'sub_sections': []})
    start_idx += 1
    for child in extracted.sub_sections:
        child_node, start_idx = enrich_sections(child, start_idx, file)
        node.sub_sections.append(child_node)
    return node, start_idx


def _build_output_model(paths: list[str]) -> type[BaseModel]:
    fields = {path.replace('/', '_'): (ExtractedDocSection, Field(...)) for path in paths}
    return create_model('Contents', **fields)


EXTRACTION_PROMPT = """
Your task is to carefully read documentation of a company and return structured contents.

Mark each header with it's own section, as well as it's sub headers recursively.
"""


def extract_contents(task: TaskInfo, docs: dict[str, str], llm: LLMClient) -> dict[str, DocSection]:
    model = _build_output_model(sorted(list(docs.keys())))

    docs_txt = f'\n\n{'-' * 20}\n'.join([
        f'FILE {path} START\n\n{txt}\n\nFILE {path} END' for path, txt in docs.items()
    ])

    messages = [
        {"role": "system", "content": EXTRACTION_PROMPT},
        {"role": "user", "content": docs_txt},
    ]

    extracted = llm.query(task, messages, model)
    result: dict[str, DocSection] = {}
    start_idx = 0
    for path in sorted(docs.keys()):
        raw_section: ExtractedDocSection = getattr(extracted, path.replace('/', '_'))
        enriched, start_idx = enrich_sections(raw_section, start_idx, file=path)
        result[path] = enriched
    return result
