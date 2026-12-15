"""Fingerprint only complete PDF sources from the assembly snapshot."""
from collections import defaultdict
import hashlib


def complete_source_hashes(pages, readers):
    used = defaultdict(set)
    for page in pages:
        used[page.source_file_id].add(page.page_index)
    hashes = set()
    for source_id, indices in used.items():
        reader = readers.get(source_id)
        if reader is not None and indices == set(range(len(reader.pages))):
            hashes.add(hashlib.sha256(reader.stream.getbuffer()).hexdigest())
    return sorted(hashes)
