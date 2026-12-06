
from pathlib import Path
from io import BytesIO, StringIO
import time

import pandas as pd
import requests
import csv


# ==================== CONFIGURATION ====================

START_YEAR = 2000
END_YEAR = 2025  # Inclusive season starting year

LEAGUES = {
    "E0": "Premier League",
    # "E1": "Championship",
    # "SP1": "La Liga",
    # "D1": "Bundesliga",
    # "I1": "Serie A",
    # "F1": "Ligue 1",
}

BASE_URL = "https://www.football-data.co.uk/mmz4281"

DATA_DIR = Path(__file__).resolve().parent / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


def parse_csv(content):
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252")

    rows = list(csv.reader(StringIO(text)))
    n_cols = len(rows[0])

    repaired = 0

    for i, row in enumerate(rows[1:], start=1):
        if len(row) > n_cols:

            # Ensure no actual information is discarded
            if any(cell.strip() for cell in row[n_cols:]):
                raise ValueError(
                    f"Non-empty extra fields in row {i + 1}"
                )

            rows[i] = row[:n_cols]
            repaired += 1

    buffer = StringIO()
    csv.writer(buffer).writerows(rows)
    buffer.seek(0)

    if repaired:
        print(f"Repaired {repaired} malformed rows")

    return pd.read_csv(buffer, low_memory=False)


# ==================== DOWNLOAD ====================

def download_data():
    datasets = []
    failures = []

    with requests.Session() as session:

        for league_code, league_name in LEAGUES.items():

            for year in range(START_YEAR, END_YEAR + 1):

                season = f"{year}/{year + 1}"
                season_code = f"{year % 100:02d}{(year + 1) % 100:02d}"

                url = f"{BASE_URL}/{season_code}/{league_code}.csv"

                file_path = RAW_DIR / f"{league_code}_{season_code}.csv"

                try:
                    # Avoid downloading files we already have
                    if file_path.exists():
                        content = file_path.read_bytes()
                    else:
                        response = session.get(url, timeout=30)
                        response.raise_for_status()
                        content = response.content
                        time.sleep(0.5)

                    # Handle historical file encodings
                    df = parse_csv(content)

                    # Check that the response contains match data
                    required = {"Date", "HomeTeam", "AwayTeam", "FTR"}

                    if not required.issubset(df.columns):
                        raise ValueError("Required columns missing")

                    # Preserve original data
                    if not file_path.exists():
                        file_path.write_bytes(content)

                    # Remove empty rows and unplayed fixtures
                    df = df.dropna(
                        subset=["HomeTeam", "AwayTeam", "FTR"]
                    ).copy()

                    # Standardise dates
                    df["Date"] = pd.to_datetime(
                        df["Date"],
                        format="mixed",
                        dayfirst=True,
                        errors="raise"
                    )

                    # Add metadata
                    df["Season"] = season
                    df["SeasonStart"] = year
                    df["League"] = league_name
                    df["LeagueCode"] = league_code
                    df["SourceURL"] = url

                    datasets.append(df)

                    print(
                        f"SUCCESS: {league_name} {season} "
                        f"({len(df)} matches)"
                    )

                except Exception as error:
                    failures.append((league_name, season, str(error)))
                    print(f"FAILED: {league_name} {season}: {error}")

    if not datasets:
        raise RuntimeError("No data was successfully loaded.")

    # Combine seasons while retaining all historical columns
    combined = pd.concat(
        datasets,
        ignore_index=True,
        sort=False
    )

    combined = combined.sort_values(
        ["Date", "LeagueCode", "HomeTeam"]
    ).reset_index(drop=True)

    output_path = PROCESSED_DIR / "football_matches.csv"
    combined.to_csv(output_path, index=False)

    print("\n========== DOWNLOAD SUMMARY ==========")
    print(f"Total matches: {len(combined):,}")
    print(f"Columns: {len(combined.columns)}")
    print(f"Successful files: {len(datasets)}")
    print(f"Failed files: {len(failures)}")
    print(f"Saved to: {output_path}")

    if failures:
        print("\nFailed downloads:")
        for failure in failures:
            print(failure)

    return combined


if __name__ == "__main__":
    df = download_data()
