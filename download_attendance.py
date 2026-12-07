
from pathlib import Path
from io import BytesIO
import re

import pandas as pd
import requests


# =========================================================
# CONFIGURATION
# =========================================================

START_YEAR = 2006
END_YEAR = 2015

SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "ethankaufman/PL-History-Dashboard/"
    "main/data/match_details.csv"
)

DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw" / "popularity"
PROCESSED_DIR = DATA_DIR / "processed"

RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# =========================================================
# CLUB NAME MAPPING
# =========================================================

# Translate official Premier League names into
# the names used in our Football-Data dataset.

NAME_MAPPING = {
    "Manchester United": "Man United",
    "Manchester City": "Man City",
    "Tottenham Hotspur": "Tottenham",
    "Newcastle United": "Newcastle",
    "West Bromwich Albion": "West Brom",
    "Wolverhampton Wanderers": "Wolves",
    "Queens Park Rangers": "QPR",
    "Sheffield Wednesday": "Sheffield Weds",
    "Nottingham Forest": "Nott'm Forest",
    "West Ham United": "West Ham",
    "Brighton & Hove Albion": "Brighton",
    "AFC Bournemouth": "Bournemouth",
    "Cardiff City": "Cardiff",
    "Leicester City": "Leicester",
    "Norwich City": "Norwich",
    "Stoke City": "Stoke",
    "Swansea City": "Swansea",
    "Hull City": "Hull",
    "Bolton Wanderers": "Bolton",
    "Blackburn Rovers": "Blackburn",
    "Charlton Athletic": "Charlton",
    "Derby County": "Derby",
    "Birmingham City": "Birmingham",
    "Leeds United": "Leeds",
    "Wigan Athletic": "Wigan",
}


# =========================================================
# DOWNLOAD SOURCE DATA
# =========================================================

def download_source():

    print("Downloading Premier League match details...")

    response = requests.get(
        SOURCE_URL,
        timeout=60
    )

    response.raise_for_status()

    print(
        f"Downloaded {len(response.content):,} bytes"
    )

    return response.content


# =========================================================
# PARSE AND FILTER HISTORICAL MATCHES
# =========================================================

def prepare_attendance(content):

    df = pd.read_csv(
        BytesIO(content),
        usecols=[
            "season",
            "date",
            "home",
            "away",
            "attendance",
            "ground",
            "ground_city"
        ]
    )

    # Extract season starting year.
    # Handles both hyphen and en-dash season formats.
    df["SeasonStart"] = (
        df["season"]
        .astype(str)
        .str.extract(r"(\d{4})")[0]
        .astype(int)
    )

    # Strict historical development cutoff
    df = df.loc[
        df["SeasonStart"].between(
            START_YEAR,
            END_YEAR
        )
    ].copy()

    assert df["SeasonStart"].max() <= END_YEAR
    assert df["SeasonStart"].min() >= START_YEAR

    # Standardise dates and attendance
    df["Date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df["Attendance"] = pd.to_numeric(
        df["attendance"],
        errors="coerce"
    )

    # Standardise team names
    df["HomeTeam"] = (
        df["home"].str.strip().replace(NAME_MAPPING)
    )

    df["AwayTeam"] = (
        df["away"].str.strip().replace(NAME_MAPPING)
    )

    df["Stadium"] = df["ground"]

    # Remove unnecessary source columns
    df = df[[
        "Date",
        "SeasonStart",
        "HomeTeam",
        "AwayTeam",
        "Attendance",
        "Stadium",
        "ground_city"
    ]].rename(columns={
        "ground_city": "StadiumCity"
    })

    return df.reset_index(drop=True)


# =========================================================
# DATA QUALITY CHECKS
# =========================================================

def audit_attendance(df):

    print("\n========== DATA AUDIT ==========")

    season_counts = (
        df.groupby("SeasonStart")
        .size()
        .rename("Matches")
    )

    print("\nMatches per season:")
    print(season_counts)

    # Each of these ten seasons should contain 380 matches
    assert (season_counts == 380).all(), (
        "Unexpected match count in one or more seasons"
    )

    print("\nTotal matches:", len(df))

    print(
        "Missing attendance:",
        df["Attendance"].isna().sum()
    )

    print(
        "Zero attendance:",
        (df["Attendance"] == 0).sum()
    )

    print(
        "Duplicate matches:",
        df.duplicated(
            ["Date", "HomeTeam", "AwayTeam"]
        ).sum()
    )

    assert not df.duplicated(
        ["Date", "HomeTeam", "AwayTeam"]
    ).any()

    assert (df["Attendance"].dropna() >= 0).all()


# =========================================================
# CREATE CLUB-SEASON ATTENDANCE FEATURES
# =========================================================

def create_attendance_features(df):

    attendance = (
        df.groupby(
            ["HomeTeam", "SeasonStart"]
        )
        .agg(
            MeanHomeAttendance=("Attendance", "mean"),
            MedianHomeAttendance=("Attendance", "median"),
            StdHomeAttendance=("Attendance", "std"),
            MinHomeAttendance=("Attendance", "min"),
            MaxHomeAttendance=("Attendance", "max"),
            HomeMatches=("Attendance", "size"),
            ValidAttendance=("Attendance", "count"),
            StadiumsUsed=("Stadium", "nunique"),
            MainStadium=(
                "Stadium",
                lambda x: (
                    x.mode().iloc[0]
                    if not x.mode().empty
                    else pd.NA
                )
            )
        )
        .reset_index()
        .rename(columns={"HomeTeam": "Team"})
    )

    attendance["AttendanceCoverage"] = (
        attendance["ValidAttendance"]
        / attendance["HomeMatches"]
    )

    return attendance


# =========================================================
# MERGE WITH OUR EXISTING DEVELOPMENT DATA
# =========================================================

def merge_development_data(attendance):

    teams = pd.read_csv(
        PROCESSED_DIR / "team_features_development.csv",
        usecols=["Team", "SeasonStart"]
    )

    teams["SeasonStart"] = (
        teams["SeasonStart"].astype(int)
    )

    # Only use the popularity development period
    teams = teams.loc[
        teams["SeasonStart"].between(
            START_YEAR,
            END_YEAR
        )
    ].drop_duplicates()

    assert teams["SeasonStart"].max() <= END_YEAR

    merged = teams.merge(
        attendance,
        on=["Team", "SeasonStart"],
        how="left",
        validate="one_to_one"
    )

    missing = merged["MeanHomeAttendance"].isna()

    if missing.any():
        print("\nMissing club-season attendance:")
        print(
            merged.loc[
                missing,
                ["Team", "SeasonStart"]
            ].to_string(index=False)
        )

    return merged


# =========================================================
# MAIN
# =========================================================

def main():

    content = download_source()

    matches = prepare_attendance(content)

    audit_attendance(matches)

    # Save only development-period match observations
    matches.to_csv(
        RAW_DIR / "attendance_matches_development.csv",
        index=False
    )

    attendance = create_attendance_features(
        matches
    )

    attendance.to_csv(
        PROCESSED_DIR / "club_attendance_raw.csv",
        index=False
    )

    merged = merge_development_data(
        attendance
    )

    merged.to_csv(
        PROCESSED_DIR / "club_attendance_development.csv",
        index=False
    )

    print("\n========== FINAL SUMMARY ==========")

    print("Match observations:", len(matches))
    print("Club-season attendance records:", len(attendance))
    print("Merged club-season records:", len(merged))

    print("\nAttendance summary:")
    print(
        merged["MeanHomeAttendance"].describe()
    )

    print("\nSaved files:")
    print(RAW_DIR / "attendance_matches_development.csv")
    print(PROCESSED_DIR / "club_attendance_raw.csv")
    print(PROCESSED_DIR / "club_attendance_development.csv")


if __name__ == "__main__":
    main()
