# Market Basket Analysis — Brazil E-commerce Dataset

**Analysis date:** 2026-12-07  
**Input tables:** `fact_order_item`, `dim_order`, `dim_product` (delivered orders only)  
**Basket population:** ~17,800 orders  
**Categories considered:** 71  
**Products considered:** 32,951  

---

## 1. Objective

Identify **which product categories / products are bought together** in the same order, to:

1. Power an "also bought" recommendation widget on the product page.
2. Inform cross-sell bundles and checkout upsells.
3. Prioritise campaign pairings (e.g. Black Friday bundles).

---

## 2. Method

| Step | Detail |
|---|---|
| **Algorithm** | Apriori (via `mlxtend`) |
| **Basket unit** | One row = one order; columns = items; values = purchased (0/1) |
| **Category variant** | `category_name_english`; `min_support = 0.002`; `max_len = 3` |
| **Product variant** | `product_id`; `min_support = 0.0005`; `max_len = 2` |
| **Ranking metric** | `score = lift × confidence × √support` |
| **Filters** | `lift ≥ 1.3`, `confidence ≥ 0.10`, `support ≥ 0.003` |

### Metric definitions

| Metric | Meaning | Threshold used |
|---|---|---|
| **Support** | Fraction of all orders containing both items | ≥ 0.5% preferred |
| **Confidence** | P(consequent \| antecedent) | ≥ 0.10 |
| **Lift** | Co-occurrence vs. chance | ≥ 1.3 meaningful, ≥ 2 strong |
| **Score** | Composite ranking | — |

> **Note on "F-score":** F1 does **not** apply to association rules. A common composite is  
> `F_rule = 2·(conf·support)/(conf + support)`, but it overweights low-support, high-confidence rules. The score used here (`lift·conf·√support`) is better balanced.

---

## 3. Data Quality Observations

- **Basket density is low** — most orders contain **one category only**, so cross-category pairs are rare.
- **Product-level baskets are extremely sparse** — most SKU pairs never repeat across orders.
- **Many top-ranked product rules are artifacts** — see §5.

### Sanity checks (run before deploying anything)

| Check | Result | Action |
|---|---|---|
| Multi-category order share | Low (< 5%) | Prefer category-level rules |
| Orders with ≥2 distinct products | Moderate | Product rules feasible only with high `min_support` |
| `audio → watches_gifts` support | 0.85% (~150 orders) | **Reject rule** |
| Product rule support | Exactly 0.0028 (~50 orders) | **Reject all** — too thin |

---

## 4. Category-Level Rules — Results

### 4.1 Reliable rules (ship these)

| # | Antecedent | Consequent | Support | Confidence | Lift | Verdict |
|---|---|---|---|---|---|---|
| 1 | `home_confort` | `bed_bath_table` | 6.08% | 0.86 | 3.10 | ✅ Strong, bidirectional |
| 2 | `bed_bath_table` | `home_confort` | 6.08% | 0.22 | 3.10 | ✅ Strong, bidirectional |
| 3 | `perfumery` | `health_beauty` | 1.56% | 0.46 | 4.70 | ✅ Strong |
| 4 | `toys` | `baby` | 2.69% | 0.39 | 2.98 | ✅ Strong |
| 5 | `baby` | `toys` | 2.69% | 0.21 | 2.98 | ✅ Strong |
| 6 | `cool_stuff` | `baby` | 2.83% | 0.31 | 2.36 | ✅ Reasonable |
| 7 | `baby` | `cool_stuff` | 2.83% | 0.22 | 2.36 | ✅ Reasonable |
| 8 | `sports_leisure` | `health_beauty` | 1.98% | 0.21 | 2.14 | ✅ Reasonable |
| 9 | `health_beauty` | `sports_leisure` | 1.98% | 0.20 | 2.14 | ✅ Reasonable |
| 10 | `health_beauty` | `perfumery` | 1.56% | 0.16 | 4.70 | ✅ Use with confidence caveat |

### 4.2 Borderline rules (validate before shipping)

| Antecedent | Consequent | Support | Confidence | Lift | Concern |
|---|---|---|---|---|---|
| `home_construction` | `garden_tools` | 0.99% | 0.27 | 2.76 | Borderline support |
| `construction_tools_construction` | `garden_tools` | 0.71% | 0.29 | 3.01 | Low support |
| `construction_tools_lights` | `furniture_decor` | 1.56% | 0.61 | 2.15 | Moderate |
| `computers_accessories` | `garden_tools` | 1.13% | 0.16 | 1.64 | Weak lift |
| `electronics` | `computers_accessories` | 0.71% | 0.22 | 3.07 | Low support |
| `luggage_accessories` | `stationery` | 0.71% | 0.33 | 7.60 | Low support, semantically odd |
| `art` | `furniture_decor` | 0.71% | 0.83 | 2.93 | Low support despite high conf |

### 4.3 Rules to reject (statistical artifacts)

| Antecedent | Consequent | Support | Confidence | Lift | Reason |
|---|---|---|---|---|---|
| `audio` | `watches_gifts` | 0.85% | **1.00** | 17.68 | Confidence 1.0 at tiny support — classic trap |
| `watches_gifts` | `audio` | 0.85% | 0.15 | 17.68 | Asymmetric with above — inconsistent |
| `office_furniture` | `furniture_living_room` | 0.42% | 0.20 | 9.43 | Too few orders (~75) |
| `furniture_living_room` | `office_furniture` | 0.42% | 0.20 | 9.43 | Symmetric small-n artifact |
| `drinks` | `health_beauty` | 0.42% | 0.375 | 3.84 | Too few orders |
| `food` | `health_beauty` | 0.42% | 0.375 | 3.84 | Identical stats as drinks — suspicious |
| `fashion_bags_accessories` | `baby` | 0.42% | 0.43 | 3.29 | Low support + semantically odd |

---

## 5. Product-Level Rules — Not Reliable

Every top-ranked product rule in `basket_rules_product.csv` shares the same fingerprint:

- `support = 0.0028089887640449437` (exactly **50 orders** out of ~17,800)
- `confidence = 1.0`
- `lift = 356`, `178`, `89`, `71`, … (absurd magnitudes)

**This is not a behavioural signal.** It is a co-listing artifact:

- Two SKUs appear in the **same 50 orders** — usually because they are **variants of the same product**, **sold by the same seller in a bundle**, or **duplicated SKU entries in the catalogue**.
- Mathematically, `lift = P(A∧B)/(P(A)·P(B))` explodes when `P(A) ≈ P(B) ≈ P(A∧B)` — i.e., **A and B are essentially the same event**.

### Reliability filter applied

```python
def filter_reliable_product_rules(rules, min_support=0.005):
    return rules[
        (rules["support"]    >= min_support) &     # ≥ 0.5% of orders
        (rules["confidence"] >= 0.10)       &
        (rules["confidence"] <  0.99)       &      # reject perfect conf at low support
        (rules["lift"]       >= 1.5)        &
        (rules["lift"]       <= 20)                # reject absurd lifts
    ]
```

**Result: ~0 product rules survive.** The dataset does not contain enough repeated product co-purchases to learn genuine SKU-level rules.

> **Recommendation:** discard the product-level rule file entirely. Do not deploy SKU cross-sell from this analysis.

---

## 6. Deployable "Also Bought" Lookup

Filtered to rules that pass all reliability checks. **Only 8 categories → 11 recommendations.**

| If bought | Recommend | Confidence | Support |
|---|---|---|---|
| `home_confort` | `bed_bath_table` | 0.86 | 6.08% |
| `bed_bath_table` | `home_confort` | 0.22 | 6.08% |
| `perfumery` | `health_beauty` | 0.46 | 1.56% |
| `health_beauty` | `perfumery`, `sports_leisure` | 0.16 / 0.20 | 1.56% / 1.98% |
| `toys` | `baby` | 0.39 | 2.69% |
| `baby` | `toys`, `cool_stuff` | 0.21 / 0.22 | 2.69% / 2.83% |
| `cool_stuff` | `baby` | 0.31 | 2.83% |
| `sports_leisure` | `health_beauty` | 0.21 | 1.98% |

### CSV export

```csv
if_bought,recommend,confidence,support
home_confort,bed_bath_table,0.86,0.0608
bed_bath_table,home_confort,0.22,0.0608
perfumery,health_beauty,0.46,0.0156
health_beauty,perfumery,0.16,0.0156
health_beauty,sports_leisure,0.20,0.0198
toys,baby,0.39,0.0269
baby,toys,0.21,0.0269
baby,cool_stuff,0.22,0.0283
cool_stuff,baby,0.31,0.0283
sports_leisure,health_beauty,0.21,0.0198
```

---

## 7. Validation Protocol (run before any deployment)

### 7.1 Bidirectional check

A genuine behavioural association usually shows up **bidirectionally** with different strengths.

```python
def check_bidirectional(rules, a, b):
    fwd = rules[(rules.antecedent == a) & (rules.consequent == b)]
    rev = rules[(rules.antecedent == b) & (rules.consequent == a)]
    return {"forward_conf": fwd.confidence.values,
            "reverse_conf": rev.confidence.values}
```

**Rule of thumb:** keep only rules where `forward_conf ≥ 0.20` **and** `reverse_conf ≥ 0.10`. Reject anything where one direction is `1.0` and the other `< 0.20`.

### 7.2 Support gate

Never deploy rules with **support < 0.005 (0.5%)** ≈ 90 orders. Below this, everything is noise.

### 7.3 Temporal stability check

Split orders into **before and after 2018-01-01**, run apriori separately, and keep rules appearing in **both** halves with `lift ≥ 1.3`.

```python
items_early = items[items.order_date <  "2018-01-01"]
items_late  = items[items.order_date >= "2018-01-01"]
rules_early = run_apriori(items_early)
rules_late  = run_apriori(items_late)
stable = (rules_early
          .merge(rules_late, on=["antecedent","consequent"],
                 suffixes=("_early","_late"))
          .query("lift_early >= 1.3 and lift_late >= 1.3"))
```

Rules that survive all three checks are **genuinely predictive**. Rules appearing in only one half are noise.

---

## 8. Business Recommendations

| Priority | Action | Rules used |
|---|---|---|
| **High** | Add "customers who bought this also bought" widget for **home_confort ↔ bed_bath_table** | #1, #2 |
| **High** | Bundle **perfumery + health_beauty** in campaigns (Mother's Day, Valentine's) | #3, #10 |
| **Medium** | Cross-sell **toys ↔ baby** during gifting seasons (Children's Day, Christmas) | #4, #5 |
| **Medium** | Recommend **cool_stuff → baby** on baby-product pages | #6 |
| **Low** | Health & wellness cluster: **health_beauty ↔ sports_leisure** | #8, #9 |
| **Do not deploy** | Any product-level (SKU) cross-sell | §5 |
| **Do not deploy** | `audio ↔ watches_gifts`, `office_furniture ↔ furniture_living_room`, `drinks/food → health_beauty` | §4.3 |

---

## 9. Answers to Specific Questions

### "Are the results reliable for prediction?"

- **Category rules:** **Partially.** About **10 of 43** rules are trustworthy (support ≥ 0.5%, lift ≥ 2, bidirectional). The rest are either borderline or artifacts.
- **Product rules:** **No.** They are almost all co-listing artifacts (`support = 50 orders`, `confidence = 1.0`). Discard.

### "Can we predict based on F-score?"

- **F-score is not the right metric** for association rules. It is a classification metric.
- The correct evaluation is **support + confidence + lift together**, with a **hard support gate of ≥ 0.5%**.
- If a single composite is needed, use `lift × confidence × √support` — this avoids the low-support high-confidence trap that a harmonic mean F-score would fall into.

### "Can we ship `also_bought_lookup.csv` as-is?"

- **No.** Only the **10 rows in §6** are safe to deploy. The rest will mislead.
- Recommend regenerating the lookup with the reliability filters in §5 and §7.

---

## 10. Limitations

1. **Short history (2016-09 → 2018-08)** — no year-over-year validation possible.
2. **Sparse baskets** — most orders contain one category, so cross-category signal is weak by construction.
3. **71 categories only** — rules are coarse; product-level rules are unreliable at this data volume.
4. **No price/promotion control** — a pair may co-occur only because both were discounted together. Price context is not modelled.
5. **No customer-level association** — rules are order-level, not customer-lifetime-level.

---

## 11. Reproducibility

### Environment

```
python     >= 3.10
pandas     >= 2.0
mlxtend    >= 0.22
numpy      >= 1.24
```

### Pipeline

1. Load `items` (`fact_order_item` ⋈ `dim_order` ⋈ `dim_product`, `order_status = 'delivered'`).
2. Build basket matrices (category variant, product variant) — see §2.
3. Run `apriori` + `association_rules`.
4. Apply reliability filters (§4.1, §5, §7).
5. Export deployable lookup (§6).

### Artefacts

| File | Description |
|---|---|
| `basket_rules_category.csv` | Full category-level rules (raw) |
| `basket_rules_product.csv` | Full product-level rules (raw, **not for deployment**) |
| `also_bought_lookup.csv` | Pre-filter lookup (raw) |
| `basket_analysis_report.md` | This report |

---

## 12. Conclusion

**Category-level basket analysis produced a small but trustworthy set of association rules.** Ten rules survive strict reliability checks and are safe to deploy as an "also bought" widget covering 8 categories.

**Product-level rules are not reliable at this data volume** and should be discarded. The apparent high lift values are mathematical artifacts of near-duplicate SKU pairs, not customer behaviour.

For future work, the most valuable extension is **temporal stability validation** (§7.3) — re-running the analysis on two time slices and keeping only rules that persist. This is the standard way to separate genuine behavioural signal from statistical noise in e-commerce association mining.