"""Evaluate a local analyst-sourced annual metrics and financial health file."""
from backend.annual_research import AnnualResearch, analyze_annual_inputs
from scripts.research_input import run_cli


if __name__ == "__main__":
    run_cli(__doc__, AnnualResearch, analyze_annual_inputs)
