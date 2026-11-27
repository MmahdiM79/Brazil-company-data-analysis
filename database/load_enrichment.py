import csv
import re
import unicodedata
from collections import defaultdict
from datetime import date

from fetch_enrichment import REFERENCE_YEARS


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file, strict=True)


def indicator_records(directory):
    for row in rows(directory / "municipality_indicators.csv"):
        yield (
            row["municipality_code"],
            row["municipality_name"],
            row["state_code"],
            int(row["reference_year"]),
            int(row["gdp_thousand_brl"]),
            int(row["population"]),
        )


def holiday_records(directory):
    return [
        (date.fromisoformat(row["calendar_date"]).isoformat(), row["holiday_name"])
        for row in rows(directory / "national_holidays.csv")
    ]


def normalized_city(name):
    text = unicodedata.normalize("NFKD", name.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text)


def link_municipalities(db, municipalities):
    candidates = defaultdict(set)
    for code, (name, state) in municipalities.items():
        candidates[normalized_city(name), state].add(code)
    lookup = {
        key: next(iter(codes)) for key, codes in candidates.items() if len(codes) == 1
    }

    for table, key, condition in (
        ("dim_customer", "customer_id", ""),
        ("dim_seller", "seller_id", "WHERE is_marketplace_seller = 1"),
    ):
        locations = db.execute(
            f"SELECT {key}, city, state_code FROM {table} JOIN dim_geography USING (geography_id) "
            f"{condition}"
        )
        updates = []
        unmatched = 0
        ambiguous = 0
        for entity_id, city, state in locations:
            city_key = (normalized_city(city), state)
            if city_key in lookup:
                updates.append((lookup[city_key], entity_id))
            elif city_key in candidates:
                ambiguous += 1
            else:
                unmatched += 1
        db.executemany(
            f"UPDATE {table} SET municipality_code = ? WHERE {key} = ?", updates
        )
        db.executemany(
            "INSERT INTO load_audit VALUES (?, ?, ?)",
            (
                (table, "municipality_matched", len(updates)),
                (table, "municipality_unmatched", unmatched),
                (table, "municipality_ambiguous", ambiguous),
            ),
        )


def load_enrichment(db, directory):
    municipalities = {}
    facts = []
    for code, name, state, year, gdp, population in indicator_records(directory):
        if municipalities.setdefault(code, (name, state)) != (name, state):
            raise ValueError(
                f"Municipality {code} has conflicting IBGE names or states"
            )
        facts.append((code, year, gdp, population))
    db.executemany(
        "INSERT INTO dim_municipality VALUES (?, ?, ?)",
        ((code, name, state) for code, (name, state) in municipalities.items()),
    )
    db.executemany(
        "INSERT INTO fact_municipality_year "
        "(municipality_code, reference_year, gdp_thousand_brl, population) VALUES (?, ?, ?, ?)",
        facts,
    )
    link_municipalities(db, municipalities)

    db.executemany(
        "UPDATE dim_date SET is_national_holiday = 0 WHERE calendar_year = ?",
        ((year,) for year in sorted(REFERENCE_YEARS)),
    )
    dates_seen = set()
    for holiday_date, name in holiday_records(directory):
        if holiday_date in dates_seen or int(holiday_date[:4]) not in REFERENCE_YEARS:
            raise ValueError(
                f"Unexpected or duplicate national holiday: {holiday_date}"
            )
        dates_seen.add(holiday_date)
        db.execute(
            "UPDATE dim_date SET is_national_holiday = 1, national_holiday_name = ? "
            "WHERE calendar_date = ?",
            (name, holiday_date),
        )
