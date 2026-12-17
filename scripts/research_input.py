"""Shared input and JSON output for local analyst research commands."""
import argparse
import json
from pathlib import Path
import sys

from pydantic import ValidationError

from backend.company_directory import ROOT, parse_directory, read_json


def run_cli(description, contract, calculate):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--schema", action="store_true", help="Print the supported JSON input schema.")
    args = parser.parse_args()
    if args.schema:
        document = contract.model_json_schema()
    else:
        if args.input is None:
            parser.error("Supply a local input file or --schema.")
        try:
            with args.input.open("rb") as stream:
                payload = stream.read(131_073)
            if len(payload) > 131_072:
                parser.error("Research inputs must be at most 128 KiB.")
            request = contract.model_validate_json(payload)
        except ValidationError as error:
            for issue in error.errors(include_input=False, include_context=False, include_url=False):
                print(".".join(map(str, issue["loc"])), issue["msg"], file=sys.stderr)
            parser.exit(2)
        except OSError:
            parser.error("Could not read the research input file.")
        directory = parse_directory(read_json(ROOT / "data" / "sec-tickers.json"))
        document = calculate(request, directory)
    print(json.dumps(document, indent=2, allow_nan=False))
