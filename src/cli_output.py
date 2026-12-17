import os
from pathlib import Path


def output_path(relative):
    """Resolve generated CLI artifacts underneath the chosen output directory."""
    output = Path(os.environ.get("CFI_OUTPUT_DIR", "generated")).resolve()
    path = (output / relative).resolve()
    if not path.is_relative_to(output):
        raise ValueError("Generated output must stay inside CFI_OUTPUT_DIR.")
    for checkout in path.parents:
        if (checkout / "src" / "financial_processor.py").is_file():
            if path.relative_to(checkout).parts[0] in {"data", "reports", "research", "tests", "docs"}:
                raise ValueError("Choose an output directory outside the checkout's reference files.")
    if path.exists() and path.stat().st_nlink > 1:
        raise ValueError("Generated output cannot overwrite a hard-linked file.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
