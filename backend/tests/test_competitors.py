"""Unit checks plus ATLAS_INTEGRATION=1 checks against the read-only local snapshot."""

import os
import unittest

from atlas.companies import competitors as module


class SortingTest(unittest.TestCase):
    def test_nulls_last_zero_losses_and_stable_ties(self):
        rows = [
            {"registration_number": k, "turnover": v}
            for k, v in [("e", None), ("d", 0), ("c", -10), ("b", 100), ("a", 100)]
        ]
        for direction, expected in [
            ("desc", ["a", "b", "d", "c", "e"]),
            ("asc", ["c", "d", "a", "b", "e"]),
        ]:
            self.assertEqual(
                [
                    r["registration_number"]
                    for r in module.select_peers(rows, 100, "turnover", direction, False)
                ],
                expected,
            )

    def test_size_filter_is_inclusive_and_optional(self):
        rows = [
            {"registration_number": str(i), "turnover": v}
            for i, v in enumerate([None, 0, 49, 50, 100, 200, 201])
        ]
        self.assertEqual(
            [r["turnover"] for r in module.select_peers(rows, 100, "turnover", "desc", True)],
            [200, 100, 50],
        )
        self.assertEqual(len(module.select_peers(rows, None, "turnover", "desc", False)), 7)
        self.assertEqual(module.select_peers(rows, 0, "turnover", "desc", True), [])

    def test_margin_unknown_for_zero_or_missing_turnover(self):
        for turnover, expected in [("0", None), (None, None), ("100", -20)]:
            row = {
                "registration_number": "1",
                "name": "Example",
                "industry": "6110",
                "industry_year": "2024",
                "metadata": {"id": "1", "year": 2025, "rounded_to_nearest": "THOUSANDS"},
                "income": {"net_turnover": turnover, "income_after_income_taxes": "-20"},
            }
            self.assertEqual(module.present(row)["margin"], expected)
            self.assertEqual(module.present(row)["profit_after_tax"], -20000)

    def test_selected_company_gets_its_global_position_in_both_directions(self):
        company = {"registration_number": "own", "turnover": 25}
        peers = [{"registration_number": str(i).zfill(2), "turnover": 100 - i} for i in range(20)]
        for direction, expected_rank in [("desc", 21), ("asc", 1)]:
            own, others, total = module.rank_population(
                company, peers, "turnover", direction, False
            )
            self.assertEqual(own["rank"], expected_rank)
            self.assertEqual(total, 21)
            self.assertEqual(len(others), 20)
            self.assertEqual(
                sorted([own["rank"], *[r["rank"] for r in others]]), list(range(1, 22))
            )
            self.assertNotIn("rank", company)
            self.assertTrue(all("rank" not in r for r in peers))

    def test_selected_ties_and_unknown_metric_share_everyones_ordering(self):
        company = {"registration_number": "b", "turnover": 100, "employees": None}
        peers = [
            {"registration_number": k, "turnover": v, "employees": e}
            for k, v, e in [("c", 100, None), ("a", 100, 0), ("d", 0, 4), ("e", None, None)]
        ]
        own, others, _ = module.rank_population(company, peers, "turnover", "desc", False)
        self.assertEqual(own["rank"], 2)
        self.assertEqual(
            [(r["registration_number"], r["rank"]) for r in others],
            [("a", 1), ("c", 3), ("d", 4), ("e", 5)],
        )
        for direction in ("desc", "asc"):
            own, others, _ = module.rank_population(company, peers, "employees", direction, False)
            self.assertEqual(own["rank"], 3)
            self.assertEqual([r["rank"] for r in others], [1, 2, 4, 5])

    def test_ineligible_company_is_context_not_a_ranked_row(self):
        company = {"registration_number": "own", "turnover": 150}
        peers = [{"registration_number": "p", "turnover": 100}]
        own, others, total = module.rank_population(
            company, peers, "turnover", "desc", False, False
        )
        self.assertIsNone(own["rank"])
        self.assertEqual(total, 1)
        self.assertEqual(others[0]["rank"], 1)

    def test_size_filter_uses_same_population_for_selected_and_others(self):
        company = {"registration_number": "own", "turnover": 100}
        peers = [
            {"registration_number": str(i), "turnover": v}
            for i, v in enumerate([None, 0, 49, 50, 100, 200, 201])
        ]
        own, others, total = module.rank_population(company, peers, "turnover", "desc", True)
        self.assertEqual(own["rank"], 3)  # Identical metric follows registration-number order.
        self.assertEqual([r["turnover"] for r in others], [200, 100, 50])
        self.assertEqual(total, 4)
        own, others, total = module.rank_population(
            dict(company, turnover=None), peers, "turnover", "desc", True
        )
        self.assertIsNone(own["rank"])
        self.assertEqual(others, [])
        self.assertEqual(total, 0)


# A company is picked from the snapshot at run time: the largest-turnover active company of the first
# NACE class whose same-year peer cohort (active, with a report) has a size in the range, in a division
# that also has other classes. Small, medium and large cohorts cover the paging and sorting paths.
COHORT_PICK = module.text("""WITH peers AS (
        SELECT replace(c.industry,'.','') AS industry, count(*) AS peers
        FROM discovery_companies c
        JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
        JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
        WHERE c.status='active' AND replace(c.industry,'.','') ~ '^[0-9]{4}$'
        GROUP BY 1
    ), cohort AS (
        SELECT industry, peers, sum(peers) OVER (PARTITION BY left(industry,2)) AS division_peers FROM peers
    )
    SELECT c.registration_number FROM cohort k
    JOIN discovery_companies c ON replace(c.industry,'.','')=k.industry AND c.status='active'
    JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year AND f.turnover>0
    JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
    WHERE k.peers BETWEEN :low AND :high AND k.division_peers>k.peers
    ORDER BY k.industry,f.turnover DESC,c.registration_number LIMIT 1""")
COHORTS = ((2025, 100, 200), (2024, 800, 1200), (2025, 2000, 3000))


def pick_company(year, low, high):
    with module.engine().connect() as conn:
        conn.execute(module.text("SET TRANSACTION READ ONLY"))
        reg = conn.execute(COHORT_PICK, {"year": year, "low": low, "high": high}).scalar()
    if reg is None:
        raise unittest.SkipTest(
            f"no {year} NACE class with {low}-{high} reporting peers in the snapshot"
        )
    return reg


@unittest.skipUnless(os.getenv("ATLAS_INTEGRATION") == "1", "requires local snapshot")
class IndustryTest(unittest.TestCase):
    def population(self, reg, year, industry):
        with module.engine().connect() as conn:
            conn.execute(module.text("SET TRANSACTION READ ONLY"))
            raw = (
                conn.execute(
                    module.text("""SELECT c.registration_number,c.name,c.industry,c.industry_year,r.metadata,r.income
                FROM discovery_companies c JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
                JOIN financial_reports r ON r.company_number=f.company_number AND r.source_id=f.source_id
                WHERE c.status='active' AND c.registration_number<>:reg AND replace(c.industry,'.','')=:industry"""),
                    {"reg": reg, "year": year, "industry": industry},
                )
                .mappings()
                .all()
            )
            for row in raw:
                view = module.financial_view(row)
                self.assertEqual(view["period_start"], f"{year}-01-01")
                self.assertEqual(view["period_end"], f"{year}-12-31")
                self.assertIn(view["type"], ["UGP", "individual"])
                self.assertEqual(view["currency"], "EUR")
            return [module.present(r) for r in raw]

    def test_global_column_sorting_pagination_and_exact_scope(self):
        for year, low, high in COHORTS:
            reg = pick_company(year, low, high)
            initial = module.load(reg, year)
            population = self.population(reg, year, initial["industry"])
            self.assertGreater(len(population), 10)
            for sort in module.SORTS:
                for direction in ("asc", "desc"):
                    result = module.load(reg, year, sort=sort, direction=direction)
                    full_population = [
                        *population,
                        {k: v for k, v in initial["company"].items() if k != "rank"},
                    ]
                    known = [r for r in full_population if r[sort] is not None]
                    known.sort(key=lambda r: r["registration_number"])
                    known.sort(key=lambda r: r[sort], reverse=direction == "desc")
                    unknown = sorted(
                        [r for r in full_population if r[sort] is None],
                        key=lambda r: r["registration_number"],
                    )
                    ranked = [dict(r, rank=i) for i, r in enumerate(known + unknown, start=1)]
                    expected = [r for r in ranked if r["registration_number"] != reg]
                    self.assertEqual(result["items"], expected[:10])
                    self.assertEqual(result["total"], len(population))
                    self.assertEqual(result["ranked_total"], len(population) + 1)
                    self.assertEqual(result["company"]["registration_number"], reg)
                    self.assertEqual(
                        result["company"],
                        next(r for r in ranked if r["registration_number"] == reg),
                    )
                    second = module.load(reg, year, sort=sort, direction=direction, offset=10)
                    self.assertEqual(second["items"], expected[10:20])
                    self.assertTrue(result["has_more"])
            last = module.load(reg, year, offset=len(population) - 1)
            self.assertEqual(len(last["items"]), 1)
            self.assertFalse(last["has_more"])

    def test_broader_scope_size_filter_and_missing_year(self):
        reg = pick_company(*COHORTS[0])
        exact = module.load(reg, 2025)
        broad = module.load(reg, 2025, "division")
        self.assertGreater(broad["total"], exact["total"])
        self.assertEqual(broad["industry"], exact["industry"][:2])
        self.assertTrue(
            all(
                r["industry"].replace(".", "").startswith(broad["industry"]) for r in broad["items"]
            )
        )
        similar = module.load(reg, 2025, similar=True)
        population = self.population(reg, 2025, exact["industry"])
        revenue = exact["company"]["turnover"]
        self.assertEqual(
            similar["total"],
            sum(
                r["turnover"] is not None and revenue / 2 <= r["turnover"] <= revenue * 2
                for r in population
            ),
        )
        self.assertEqual(similar["ranked_total"], similar["total"] + 1)
        for result in (exact, broad, similar):
            ranks = [r["rank"] for r in result["items"]]
            self.assertEqual(ranks, sorted(ranks))
            self.assertNotIn(result["company"]["rank"], ranks)
        missing = module.load(reg, 1900)
        self.assertIsNone(missing["company"]["turnover"])
        self.assertEqual(missing["items"], [])
        self.assertEqual(missing["total"], 0)
        self.assertEqual(missing["ranked_total"], 0)
        self.assertIsNone(missing["company"]["rank"])
        self.assertEqual(missing["company_rank_reason"], "missing_report")

    def test_inactive_selected_company_stays_out_of_active_ranking(self):
        with module.engine().connect() as conn:
            conn.execute(module.text("SET TRANSACTION READ ONLY"))
            selected = (
                conn.execute(
                    module.text("""SELECT c.registration_number,f.year FROM discovery_companies c
                JOIN discovery_financials f ON f.company_number=c.registration_number
                WHERE c.status<>'active' AND replace(c.industry,'.','') ~ '^[0-9]{2,4}$'
                ORDER BY f.year DESC,c.registration_number LIMIT 1""")
                )
                .mappings()
                .one()
            )
        result = module.load(selected["registration_number"], selected["year"])
        self.assertIsNotNone(result["company"]["report_id"])
        self.assertIsNone(result["company"]["rank"])
        self.assertEqual(result["company_rank_reason"], "inactive")
        self.assertEqual(result["ranked_total"], result["total"])
        self.assertTrue(all(r["rank"] >= 1 for r in result["items"]))


if __name__ == "__main__":
    unittest.main()
