import os
from pathlib import Path


def output_path(relative):
    """Resolve generated CLI artifacts underneath the chosen output directory."""
    path = Path(os.environ.get("CFI_OUTPUT_DIR", "generated")) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
