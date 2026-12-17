"""Evaluate a local analyst-sourced market and peer research file."""
import argparse
import json
from pathlib import Path
import sys

from pydantic import ValidationError

from backend.company_directory import ROOT, parse_directory, read_json
from backend.market_research import MarketResearch, compare_market_inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--schema", action="store_true", help="Print the supported JSON input schema.")
    args = parser.parse_args()
    if args.schema:
        document = MarketResearch.model_json_schema()
    else:
        if args.input is None:
            parser.error("Supply a local input file or --schema.")
        try:
            with args.input.open("rb") as stream:
                payload = stream.read(131_073)
            if len(payload) > 131_072:
                parser.error("Market research inputs must be at most 128 KiB.")
            request = MarketResearch.model_validate_json(payload)
        except ValidationError as error:
            for issue in error.errors(include_input=False, include_context=False, include_url=False):
                print(".".join(map(str, issue["loc"])), issue["msg"], file=sys.stderr)
            parser.exit(2)
        except OSError:
            parser.error("Could not read the market research input file.")
        directory = parse_directory(read_json(ROOT / "data" / "sec-tickers.json"))
        document = compare_market_inputs(request, directory)
    print(json.dumps(document, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
