import csv
from pathlib import Path
from collections import Counter

for season in ["0304", "0405"]:
    path = Path(f"data/raw/E0_{season}.csv")

    with open(path, encoding="cp1252", newline="") as f:
        rows = list(csv.reader(f))

    n_cols = len(rows[0])

    print(f"\nSeason: {season}")
    print(f"Expected columns: {n_cols}")
    print(f"Row lengths: {Counter(map(len, rows))}")

    malformed = [
        row for row in rows[1:]
        if len(row) > n_cols
    ]

    print(f"Malformed rows: {len(malformed)}")

    nonempty_extra = [
        row for row in malformed
        if any(cell.strip() for cell in row[n_cols:])
    ]

    print(f"Rows with non-empty extra fields: {len(nonempty_extra)}")

    if malformed:
        print("Example extra fields:", malformed[0][n_cols:])