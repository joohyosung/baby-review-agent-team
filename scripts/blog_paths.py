"""Single source/data root. No environment, request, cwd, or legacy aliases.

Use the canonical source location when invoking Python. Historical recorded
absolute evidence paths are intentionally not translated after relocation.
"""
from pathlib import Path


def project_root() -> Path:
    """Return this installation's root, rejecting noncanonical source aliases."""
    source = Path(__file__)
    if not source.is_absolute() or '..' in source.parts or source != source.resolve():
        raise ValueError('project source path must be absolute and canonical; aliases are unsupported')
    if source.name != 'blog_paths.py' or source.parent.name != 'scripts':
        raise ValueError('project source layout must be <root>/scripts/blog_paths.py')
    return source.parent.parent
