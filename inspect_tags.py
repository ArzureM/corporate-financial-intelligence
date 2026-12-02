
from src.sec_client import SECClient


def main():
    client = SECClient()

    data = client.get_company_facts("0001018724")

    facts = data["facts"]["us-gaap"]

    print("AMAZON CAPITAL EXPENDITURE TAGS\n")

    keywords = [
        "propertyplant",
        "capitalexpenditure",
        "productiveassets",
        "paymentstoacquire",
        "paymentstoadd"
    ]

    for tag, details in sorted(facts.items()):

        if not any(
            keyword in tag.lower()
            for keyword in keywords
        ):
            continue

        entries = details["units"].get("USD", [])

        annual = [
            entry for entry in entries
            if entry.get("form") in ("10-K", "10-K/A")
            and entry.get("start")
            and entry["end"] >= "2021-01-01"
        ]

        if not annual:
            continue

        latest = max(
            annual,
            key=lambda entry: (
                entry["end"],
                entry["filed"]
            )
        )

        print(f"Tag: {tag}")
        print(f"Label: {details.get('label', '')}")
        print(f"Start: {latest['start']}")
        print(f"End: {latest['end']}")
        print(f"Value: ${latest['val'] / 1e9:.2f}B")
        print("-" * 60)


if __name__ == "__main__":
    main()
