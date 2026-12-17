"""Evaluate a local analyst-sourced market and peer research file."""
from backend.market_research import MarketResearch, compare_market_inputs
from scripts.research_input import run_cli


if __name__ == "__main__":
    run_cli(__doc__, MarketResearch, compare_market_inputs)
