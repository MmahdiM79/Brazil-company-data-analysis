import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile

ENRICHMENT_DIR = Path(__file__).resolve().parent / "enrichment"
INDICATOR_FIELDS = (
    "municipality_code",
    "municipality_name",
    "state_code",
    "reference_year",
    "gdp_thousand_brl",
    "population",
)
REFERENCE_YEARS = {2016, 2017, 2018}
SIDRA_API = "https://apisidra.ibge.gov.br/values"
SOURCE_VARIABLES = {
    "gdp": (5938, "37", "40"),
    "population": (6579, "9324", "45"),
}
MUNICIPALITY_NAME = re.compile(r"(.+?)(?: - ([A-Z]{2})| \(([A-Z]{2})\))")


def download(table, variable):
    years = ",".join(map(str, sorted(REFERENCE_YEARS)))
    url = f"{SIDRA_API}/t/{table}/n6/all/v/{variable}/p/{years}"
    response = subprocess.run(
        [
            "curl",
            "-q",
            "--fail",
            "--silent",
            "--show-error",
            "--compressed",
            "--retry",
            "2",
            "--max-time",
            "120",
            url,
        ],
        check=True,
        capture_output=True,
    )
    return json.loads(response.stdout)


def parse_series(rows, variable, unit):
    values = {}
    for row in rows[1:]:
        if (row["NC"], row["D2C"], row["MC"]) != ("6", variable, unit):
            raise ValueError(f"Unexpected SIDRA dimensions for variable {variable}")
        code = row["D1C"]
        year = int(row["D3C"])
        name = MUNICIPALITY_NAME.fullmatch(row["D1N"])
        if (
            not re.fullmatch(r"[0-9]{7}", code)
            or year not in REFERENCE_YEARS
            or name is None
        ):
            raise ValueError(
                f"Invalid municipality-year in SIDRA variable {variable}: {code}, {year}"
            )
        if row["V"] in {"...", "..", "-", "X", ""}:
            continue
        key = (code, year)
        if key in values:
            raise ValueError(
                f"Duplicate municipality-year for SIDRA variable {variable}: {key}"
            )
        value = int(row["V"])
        if value <= 0:
            raise ValueError(f"Invalid value for SIDRA variable {variable}: {key}")
        values[key] = (name[1], name[2] or name[3], value)

    coverage = Counter(year for _, year in values)
    if set(coverage) != REFERENCE_YEARS or min(coverage.values()) < 5500:
        raise ValueError(
            f"Incomplete SIDRA municipality coverage for variable {variable}: {coverage}"
        )
    return values


def write_snapshot(gdp_rows, population_rows, output):
    gdp = parse_series(gdp_rows, *SOURCE_VARIABLES["gdp"][1:])
    population = parse_series(population_rows, *SOURCE_VARIABLES["population"][1:])
    if gdp.keys() != population.keys():
        raise ValueError(
            "IBGE GDP and population cover different municipality-year keys"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=output.parent, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        try:
            writer = csv.writer(temporary, lineterminator="\n")
            writer.writerow(INDICATOR_FIELDS)
            for (code, year), (name, state, amount) in sorted(gdp.items()):
                pop_name, pop_state, residents = population[code, year]
                if (name, state) != (pop_name, pop_state):
                    raise ValueError(
                        f"IBGE municipality names differ for {code} in {year}"
                    )
                writer.writerow((code, name, state, year, amount, residents))
            temporary.close()
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)
    return len(gdp)


def main():
    parser = argparse.ArgumentParser(
        description="Refresh the official IBGE indicator snapshot"
    )
    parser.add_argument(
        "--output", type=Path, default=ENRICHMENT_DIR / "municipality_indicators.csv"
    )
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [
            pool.submit(download, table, variable)
            for table, variable, _ in SOURCE_VARIABLES.values()
        ]
        gdp, population = (task.result() for task in tasks)
    count = write_snapshot(gdp, population, args.output)
    print(f"Wrote {count:,} municipality-year records to {args.output}")


if __name__ == "__main__":
    main()
