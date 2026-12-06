import pandas as pd

df = pd.read_csv(
    "data/processed/football_matches.csv",
    parse_dates=["Date"],
    low_memory=False
)

# Check completeness by season
summary = df.groupby("Season").size().to_frame("Matches")
summary["Missing"] = 380 - summary["Matches"]

print(summary)

# Check for duplicate matches
duplicates = df.duplicated(
    subset=["Date", "HomeTeam", "AwayTeam"]
).sum()

print(f"\nDuplicate matches: {duplicates}")

# Check odds availability
odds = ["B365H", "B365D", "B365A",
        "PSH", "PSD", "PSA",
        "AvgH", "AvgD", "AvgA"]

coverage = df.groupby("Season")[odds].count()

print("\nOdds coverage:")
print(coverage.to_string())