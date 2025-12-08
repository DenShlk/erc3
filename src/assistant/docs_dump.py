from pathlib import Path
from erc3 import Erc3Client



def dump_docs(api: Erc3Client, force: bool = False) -> Path:
    """Dump wiki docs to directory named by sha1 hash."""
    wiki_list = api.list_wiki()
    sha1 = wiki_list.sha1
    paths = wiki_list.paths
    
    dump_dir = Path('./projects') / sha1 / 'docs'
    
    if dump_dir.exists() and not force:
        print(f"Docs already exist at {dump_dir}, skipping dump (use force=True to overwrite)")
        return dump_dir
    
    dump_dir.mkdir(parents=True, exist_ok=True)
    print(f"Dumping docs to {dump_dir}...")
    
    for path in paths:
        wiki_content = api.load_wiki(path)
        file_path = dump_dir / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(wiki_content.content, encoding='utf-8')
        print(f"  Dumped: {path}")
    
    print(f"Successfully dumped {len(paths)} files to {dump_dir}")
    return dump_dir