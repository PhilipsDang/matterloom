"""Score normalized amounts and complete dates by page on three fictional pages."""
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from matterloom.review import Review
from matterloom.store import Store

# A receipt's date and amount form two distinct targets. September 2026 on
# the payroll sheet is a pay period and does not name a complete calendar date.
LABELS = {
    "A06": {1: ["CNY 40000", "2026-10-10"], 2: ["CNY 20000", "2026-10-22"]},
    "B04": {1: ["CNY 8000", "CNY 7600", "CNY 700", "CNY 6900", "2026-10-05"]},
}


def main():
    results = []
    with tempfile.TemporaryDirectory() as folder:
        store = Store(folder)
        review = Review(store)
        for prefix, labels in LABELS.items():
            path, = (ROOT / "samples").glob(f"*/{prefix}_*")
            matter = store.create_matter(prefix)
            doc = store.ingest(matter, path.name, path.read_bytes(), False)["document"]
            review.extract(matter, doc["id"])
            found = Counter()
            for fact in review.facts(matter)["facts"]:
                value = fact["current"]["normalized_value"]
                if value and fact["current"]["kind"] in {"date", "amount"}:
                    found[(fact["evidence"][0]["page_number"], value)] += 1
            for page, values in labels.items():
                expected = Counter(values)
                actual = Counter({v: n for (p, v), n in found.items() if p == page})
                results.append(dict(file=prefix, page=page, expected=values,
                                    matched=list((actual & expected).elements()),
                                    missed=list((expected - actual).elements()),
                                    extra=list((actual - expected).elements())))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
