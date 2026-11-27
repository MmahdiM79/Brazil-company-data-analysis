import csv
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from database import fetch_enrichment


def sidra_row(code, year, variable, unit, name, value):
    return {
        "NC": "6",
        "D1C": code,
        "D1N": name,
        "D2C": variable,
        "D3C": str(year),
        "MC": unit,
        "V": str(value),
    }


class EnrichmentRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gdp = [{}]
        cls.population = [{}]
        for offset in range(5500):
            code = str(3500000 + offset)
            name = f"Município {offset}"
            for year in (2016, 2017, 2018):
                cls.gdp.append(
                    sidra_row(code, year, "37", "40", f"{name} - SP", 1000 + offset)
                )
                cls.population.append(
                    sidra_row(code, year, "9324", "45", f"{name} (SP)", 100 + offset)
                )
        cls.population.append(
            sidra_row("9999999", 2018, "9324", "45", "Sem estimativa (SP)", "...")
        )

    def test_refresh_joins_valid_series_by_municipality_and_year(self):
        def download(table, variable):
            return {(5938, "37"): self.gdp, (6579, "9324"): self.population}[
                table, variable
            ]

        with TemporaryDirectory() as directory:
            output = Path(directory) / "municipality_indicators.csv"
            output.write_text("old snapshot", encoding="utf-8")
            with (
                patch.object(fetch_enrichment, "download", side_effect=download),
                patch.object(
                    sys, "argv", ["fetch_enrichment.py", "--output", str(output)]
                ),
                patch("builtins.print") as report,
            ):
                fetch_enrichment.main()
            report.assert_called_once_with(
                f"Wrote 16,500 municipality-year records to {output}"
            )
            with output.open(encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 16_500)
            self.assertEqual(
                rows[0],
                dict(
                    zip(
                        fetch_enrichment.INDICATOR_FIELDS,
                        ("3500000", "Município 0", "SP", "2016", "1000", "100"),
                        strict=True,
                    )
                ),
            )
            self.assertEqual(
                (rows[-1]["municipality_code"], rows[-1]["reference_year"]),
                ("3505499", "2018"),
            )

    def test_incomplete_or_inconsistent_series_preserve_snapshot(self):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            output = work / "municipality_indicators.csv"
            previous = b"previous verified snapshot\n"
            output.write_bytes(previous)
            conflicting_names = list(self.population)
            conflicting_names[2] = dict(
                conflicting_names[2], D1N="Outro município (SP)"
            )
            cases = (
                (self.population[:-2], "Incomplete SIDRA municipality coverage"),
                (conflicting_names, "IBGE municipality names differ"),
            )
            for population, error in cases:
                with self.subTest(error=error):
                    with self.assertRaisesRegex(ValueError, error):
                        fetch_enrichment.write_snapshot(self.gdp, population, output)
                    self.assertEqual(output.read_bytes(), previous)
                    self.assertEqual(list(work.iterdir()), [output])

    def test_sidra_download_parses_json_and_requests_expected_dimensions(self):
        response = subprocess.CompletedProcess([], 0, stdout=b'[{"D3C":"Ano"}]')
        with patch.object(
            fetch_enrichment.subprocess, "run", return_value=response
        ) as run:
            self.assertEqual(fetch_enrichment.download(5938, "37"), [{"D3C": "Ano"}])
        self.assertEqual(
            run.call_args.args[0][-1],
            "https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2016,2017,2018",
        )
        self.assertTrue(run.call_args.kwargs["check"])

    def test_rejects_sidra_response_with_wrong_unit(self):
        record = dict(self.gdp[1], MC="45")
        with self.assertRaisesRegex(ValueError, "Unexpected SIDRA dimensions"):
            fetch_enrichment.parse_series([{}, record], "37", "40")
