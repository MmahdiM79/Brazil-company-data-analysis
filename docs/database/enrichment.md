# Collecting the enrichment data

The warehouse uses committed snapshots under [database/enrichment](../../database/enrichment/). After setup, `make build-db` reads these files offline. Only the municipal indicator CSV is refreshed by `make fetch-enrichment`. The holiday transcription and state mesh are updated separately.

## Federal holiday calendar

`national_holidays.csv` is a manual transcription of the dates labeled national holidays in the Brazilian federal calendars for 2016–2018. To reproduce it, review Article 1 of each ordinance, record each national holiday as an ISO date, translate its name to English, and attach the corresponding `source_reference` below. The committed file contains nine dates per year. The scope covers national dates listed by the ordinances. Optional observances (`ponto facultativo`), state holidays, and municipal holidays fall outside it.

| Year | Source reference | Ordinance |
| --- | --- | --- |
| 2016 | `portaria_630_2015` | [Portaria nº 630 of 31 December 2015](https://legis.sigepe.gov.br/sigepe-bgp-ws-legis/legis-service/download/?id=0000359629-ALPDF%2F2018) |
| 2017 | `portaria_369_2016` | [Portaria nº 369 of 29 November 2016](https://www.gov.br/servidor/pt-br/arquivos/161129_port_369_feriados_2017.pdf) |
| 2018 | `portaria_468_2017` | [Portaria nº 468 of 22 December 2017](https://legis.sigepe.gov.br/sigepe-bgp-ws-legis/legis-service/download/?id=0000359052-ALPDF%2F2018) |

The loader rejects duplicate or out-of-range dates. It sets the holiday flag to zero for unlisted days in 2016–2018 and leaves it `NULL` outside that period. The checker compares the stored dates and names with the CSV, requires 27 holidays, and verifies the coverage boundary.

## IBGE municipal GDP and population

Run `make fetch-enrichment` from the repository root with internet access and `curl`. The [fetch script](../../database/fetch_enrichment.py) queries two SIDRA endpoints for all municipalities (level N6) in 2016, 2017, and 2018.

| Indicator | SIDRA table and variable | Source unit |
| --- | --- | --- |
| Nominal GDP | [Table 5938, variable 37](https://sidra.ibge.gov.br/tabela/5938) | Thousands of Brazilian reais |
| Estimated resident population | [Table 6579, variable 9324](https://sidra.ibge.gov.br/tabela/6579) | People |

The script checks each response's territorial level, variable and unit codes, seven-digit municipality codes, year, municipality labels, positive integer values, and unique municipality-year keys. SIDRA missing-value markers are skipped. Each series must contain at least 5,500 valid rows per reference year. The two series must have identical keys, names, and states. The script sorts by code and year and replaces `municipality_indicators.csv` only after writing a validated snapshot. The committed file contains 5,570 municipalities per year. Official revisions can change the result of a future refresh. Use the committed file for an exact input version.

The loader links Olist customers and marketplace sellers by a unique combination of state and normalized city name. Normalization folds case and removes accents, spacing, and punctuation. Ambiguous and unmatched city names keep a `NULL` municipality code and are counted in `load_audit`. The join represents an exact normalized name match. It does not infer a municipality from a ZIP prefix or use fuzzy spelling matches.

The year in the data is the reference year. The January 1 calendar key in the fact is a join key. The snapshot does not store release dates or historical publication vintages. Confirm what was actually published by the model's prediction cutoff before using annual values as model features.

## IBGE state boundaries

`ibge_state_boundaries.geojson` is the saved response from the IBGE Malhas API for Brazil, with state subdivisions and maximum detail. To obtain a candidate replacement, download the linked GeoJSON using `curl --fail --location --compressed`, then confirm it has 27 distinct state codes and rerun the warehouse build and tests before replacing the committed input. The committed response has SHA-256 `4435b2e0e62de6d68f5c5387e01efc31655242948ae9434b78a3b5b05582e497`. The live API can return a different boundary version. [Exact GeoJSON request](https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application%2Fvnd.geo%2Bjson&qualidade=maxima&intrarregiao=UF)

The build checks each finite Olist coordinate against the polygon of its declared state. Points on the mesh boundary, outside the declared state, or with invalid coordinates are excluded and recorded in `load_issue`. A point near a coastline or state border can be excluded because the mesh is simplified. The loader uses the median latitude and longitude of distinct accepted coordinate pairs for each ZIP prefix and state. If that median falls outside or on the boundary, it uses the nearest accepted observation. ZIP prefixes without an accepted point keep `NULL` coordinates. The state check screens gross location errors. It does not verify the ZIP prefix or supply rooftop-level accuracy.
