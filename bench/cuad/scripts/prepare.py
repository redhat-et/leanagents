"""Build the contract set from CUADv1.json.

Usage: uv run scripts/prepare.py path/to/CUADv1.json

Picks contracts spread evenly over the size range, so the set has the same mix
of short and long documents as CUAD, and always picks the same ones.
"""

import csv
import json
import sys
import textwrap
from pathlib import Path

COUNT = 20
MIN_BYTES, MAX_BYTES = 8_000, 130_000
MAX_TOTAL = 1_000_000  # one ConfigMap holds at most 1 MiB
LINE_WIDTH = 500  # OpenCode shortens lines over 2,000 characters

CATEGORIES = {
    "parties": "Parties",
    "agreement_date": "Agreement Date",
    "expiration_date": "Expiration Date",
    "renewal_term": "Renewal Term",
    "renewal_notice": "Notice Period To Terminate Renewal",
    "governing_law": "Governing Law",
    "termination_for_convenience": "Termination For Convenience",
    "assignment": "Anti-Assignment",
    "liability_cap": "Cap On Liability",
    "audit_rights": "Audit Rights",
}


def wrap(text: str) -> str:
    """Break long lines at spaces. No words are changed."""
    lines = []
    for line in text.splitlines():
        lines += textwrap.wrap(
            line, LINE_WIDTH, break_long_words=False, break_on_hyphens=False
        ) or [""]
    return "\n".join(lines) + "\n"


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out = root / "contracts"
    out.mkdir(exist_ok=True)

    docs = []
    for doc in json.loads(Path(sys.argv[1]).read_text())["data"]:
        body = doc["paragraphs"][0]
        text = wrap(body["context"])
        size = len(text.encode())
        if MIN_BYTES <= size <= MAX_BYTES:
            docs.append((size, doc["title"], text, body["qas"]))
    docs.sort(key=lambda d: d[:2])

    picked = [docs[int(len(docs) * (i + 0.5) / COUNT)] for i in range(COUNT)]
    total = sum(d[0] for d in picked)
    if total > MAX_TOTAL:
        sys.exit(f"{total} bytes do not fit into one ConfigMap")

    labels = {}
    with (root / "manifest.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "bytes", "cuad_title"])
        # Mix the sizes, so that every part of a run has short and long ones.
        order = [picked[i * 7 % COUNT] for i in range(COUNT)]
        for n, (size, title, text, qas) in enumerate(order, 1):
            doc_id = f"{n:02}"
            (out / f"{doc_id}.txt").write_text(text)
            writer.writerow([doc_id, size, title])
            marked = {q["id"].rsplit("__", 1)[-1]: q["answers"] for q in qas}
            labels[doc_id] = {k: [a["text"] for a in marked[c]] for k, c in CATEGORIES.items()}
    (root / "labels.json").write_text(json.dumps(labels, indent=2) + "\n")
    print(f"{COUNT} contracts, {total:,} bytes")


if __name__ == "__main__":
    main()
