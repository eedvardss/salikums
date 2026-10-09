"""Public projection checks and opt-in, read-only local EIS integration checks."""
import os
import unittest
from unittest.mock import patch

from sqlalchemy import text

from atlas import procurement as module
from atlas.domain import contains_pattern, search_text
from atlas.publication import PublicationUnavailable


def verified_row(**updates):
    row = {
        "company_number": "40000000001",
        "company_name": "Example SIA",
        "buyer_number": "40000000002",
        "buyer_name": "Example buyer SIA",
        "supplier_number": "40000000001",
        "supplier_name": "Example SIA",
        "source_id": "eis_e_iepirkumi_rezultati_2026:12",
        "data": {
            "role": "Piegādātājs",
            "Iepirkuma_nosaukums": "Grāmatvedības pakalpojumi",
            "Iepirkuma_identifikacijas_numurs": "Example 2026/1",
            "Iepirkuma_ID": "123",
            "Noslegta_liguma_dok_ID": "456",
            "Saistita_liguma_ID": "455",
            "Liguma_dok_veids": "Grozījumi",
            "Liguma_dok_noslegsanas_datums": "12.02.2026",
            "Liguma_dok_publicesanas_datums": "13.02.2026",
            "Aktuala_liguma_summa": "1 200,50",
            "Aktuala_liguma_summas_valuta": "EUR",
            "Sakotneja_liguma_summa": "",
            "source_file": "eis_e_iepirkumi_rezultati_2026.csv",
            "Hipersaite_EIS_kura_pieejams_zinojums": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/123",
            "Hipersaite_uz_IUB_publikaciju": "https://www.iub.gov.lv/lv/iubsearch/123",
            "Uzvaretaja_nosaukums": "PRIVATE_SOURCE_COUNTERPART",
            "Uzvaretaja_registracijas_numurs": "PRIVATE_SOURCE_IDENTIFIER",
            "Pasutitaja_nosaukums": "PRIVATE_SOURCE_BUYER",
            "email": "PRIVATE_CONTACT",
            "future_unknown_field": "PRIVATE_UNREVIEWED_FIELD",
        },
    }
    row.update(updates)
    return row


class ProcurementProjectionTest(unittest.TestCase):
    def test_projection_retains_document_lineage_without_raw_person_fields(self):
        result = module.present(verified_row())
        self.assertEqual(result["company"], {"registration_number": "40000000001", "name": "Example SIA"})
        self.assertEqual(result["role"], "supplier")
        self.assertEqual(result["document_id"], "456")
        self.assertEqual(result["related_document_id"], "455")
        self.assertEqual(result["document_kind"], "Grozījumi")
        self.assertEqual(result["procurement_identifier"], "Example 2026/1")
        self.assertEqual(result["amount"], 1200.5)
        self.assertIsNone(result["initial_amount"])
        self.assertIsNone(result["initial_currency"])
        self.assertEqual(result["signed_on"], "2026-02-12")
        self.assertEqual(result["published_on"], "2026-02-13")
        self.assertNotIn("raw", result)
        self.assertNotIn("data", result)
        self.assertNotIn("PRIVATE_", repr(result))
        self.assertIn(":eis_e_iepirkumi_rezultati_2026:12", result["id"])

    def test_unverified_counterpart_stays_null_without_raw_name_fallback(self):
        result = module.present(verified_row(buyer_number=None, buyer_name=None, supplier_number=None, supplier_name=None))
        self.assertIsNone(result["buyer"])
        self.assertIsNone(result["supplier"])
        self.assertNotIn("PRIVATE_", repr(result))
        bad = verified_row(company_number=None)
        with self.assertRaises(ValueError):
            module.present(bad)

    def test_unknown_and_zero_amounts_dates_and_currencies_remain_distinct(self):
        for raw, expected in [(None, None), ("", None), ("0", 0), ("-2,5", -2.5), ("NaN", None), ("Infinity", None), ("1e1000", None), ("not money", None)]:
            with self.subTest(raw=raw):
                self.assertEqual(module.source_amount(raw), expected)
        for raw, expected in [("29.02.2024", "2024-02-29"), ("29.02.2025", None), ("2024-01-31", "2024-01-31"), ("01.02.2024.", "2024-02-01"), ("2026", None), ("", None)]:
            with self.subTest(raw=raw):
                self.assertEqual(module.source_date(raw), expected)
        row = verified_row()
        row["data"].update(Aktuala_liguma_summa="", Aktuala_liguma_summas_valuta="LATI")
        result = module.present(row)
        self.assertIsNone(result["amount"])
        self.assertEqual(result["currency"], "LATI")

    def test_official_link_allowlist_rejects_host_and_credential_tricks(self):
        row = verified_row()
        for value in ["javascript:alert(1)", "https://www.eis.gov.lv.evil.invalid/x", "https://www.eis.gov.lv@evil.invalid/x", "https://user@www.eis.gov.lv/x", "http://www.eis.gov.lv/x", "https://www.eis.gov.lv:8443/x", "https://[invalid", "https://www.eis.gov.lv/\nfoo"]:
            with self.subTest(value=value):
                row["data"]["Hipersaite_EIS_kura_pieejams_zinojums"] = value
                self.assertEqual(module.present(row)["source_url"], module.SOURCE_URL)
        row["data"]["Hipersaite_uz_IUB_publikaciju"] = "https://evil.invalid/x"
        self.assertIsNone(module.present(row)["iub_url"])

    def test_literal_search_normalizes_latvian_and_escapes_wildcards(self):
        self.assertEqual(contains_pattern("GRĀMATVEDĪBA"), "%gramatvediba%")
        self.assertEqual(contains_pattern("100%_\\"), "%100\\%\\_\\\\%")

    def test_official_iub_pvs_and_eform_links_retained_without_wildcard_hosts(self):
        row = verified_row()
        for host in ("pvs.iub.gov.lv", "eformsb.pvs.iub.gov.lv"):
            url = f"https://{host}/show/123"
            with self.subTest(host=host):
                row["data"]["Hipersaite_uz_IUB_publikaciju"] = url
                self.assertEqual(module.present(row)["iub_url"], url)
        rejected = [
            "https://pvs.iub.gov.lv.evil.invalid/show/123",
            "https://eformsb.pvs.iub.gov.lv.evil.invalid/show/123",
            "https://other.pvs.iub.gov.lv/show/123",
            "https://pvs.iub.gov.lv@evil.invalid/show/123",
            "https://eformsb.pvs.iub.gov.lv@evil.invalid/show/123",
            "https://user@pvs.iub.gov.lv/show/123",
            "https://user:password@eformsb.pvs.iub.gov.lv/show/123",
            "https://pvs.iub.gov.lv:8443/show/123",
            "http://eformsb.pvs.iub.gov.lv/show/123",
        ]
        for url in rejected:
            with self.subTest(url=url):
                row["data"]["Hipersaite_uz_IUB_publikaciju"] = url
                self.assertIsNone(module.present(row)["iub_url"])

    def test_publication_gate_runs_before_validation_or_database_access(self):
        with patch.dict(os.environ, {"ATLAS_PUBLIC_MODE": "true", "ATLAS_PUBLIC_LAUNCH_APPROVED": "true", "ATLAS_PERSON_PUBLICATION_APPROVED": "false"}), patch.object(module, "engine") as database:
            with self.assertRaises(PublicationUnavailable):
                module.search(company="malformed")
            database.assert_not_called()

    def test_invalid_role_or_nonexact_company_never_opens_database(self):
        with patch.object(module, "require_publication"), patch.object(module, "engine") as database:
            for kwargs in [{"role": "other"}, {"company": "400030"}, {"company": "40003900010 OR 1=1"}, {"company": "４０００３９０００１０"}]:
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    module.search(**kwargs)
            database.assert_not_called()

    def test_unfiltered_first_pages_are_cached_but_filters_and_the_gate_are_not(self):
        module._list_cache = module.ByteLRU(max_entries=4, size=lambda _: 1)
        with patch.object(module, "_search", side_effect=lambda *a: {"args": a}) as search, patch.object(
            module, "require_publication"
        ) as gate:
            self.assertEqual(module.search(), module.search())
            self.assertEqual(search.call_count, 1)
            self.assertEqual(gate.call_count, 2)
            module.search(offset=20)
            module.search(q="pasts")
            module.search(q="pasts")
            module.search(company="40003900011")
            self.assertEqual(search.call_count, 5)


@unittest.skipUnless(os.getenv("ATLAS_INTEGRATION") == "1", "requires local imported EIS snapshot")
class ProcurementIntegrationTest(unittest.TestCase):
    def setUp(self):
        # Tests exercise the local preview, not public launch approvals.
        self.environment = patch.dict(os.environ, {"ATLAS_PUBLIC_MODE": "false"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def population(self, company):
        with module.engine().connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text("SET LOCAL statement_timeout='8s'"))
            rows = conn.execute(text("""
                SELECT r.source_id, r.data,
                    c.registration_number AS company_number, c.name AS company_name,
                    buyer.registration_number AS buyer_number, buyer.name AS buyer_name,
                    supplier.registration_number AS supplier_number, supplier.name AS supplier_name
            """ + module._FROM + " WHERE r.table_name='eis_contracts' AND r.company_number=:company AND " + module._ASSOCIATION), {"company": company}).mappings().all()
        return rows

    def test_three_representative_companies_have_complete_stable_pagination(self):
        for company, observed_count in [("40003900010", 450), ("40003900012", 112), ("40103900008", 1)]:
            with self.subTest(company=company):
                population = self.population(company)
                self.assertEqual(len(population), observed_count, "September 2026 EIS fixture changed")
                first = module.search(company=company, limit=20)
                second = module.search(company=company, limit=20, offset=20)
                self.assertEqual(first["total"], observed_count)
                self.assertEqual(second["total"], observed_count)
                self.assertEqual(first["items"], module.search(company=company, limit=20)["items"])
                self.assertFalse({r["id"] for r in first["items"]} & {r["id"] for r in second["items"]})
                self.assertTrue(all(r["company"]["registration_number"] == company for r in first["items"] + second["items"]))
                self.assertTrue(first["snapshot_at"])
                self.assertEqual(first["source_url"], module.SOURCE_URL)
                self.assertIn("nevis unikāli", first["coverage_note"])
                last = module.search(company=company, offset=observed_count - 1)
                self.assertEqual(len(last["items"]), 1)
                self.assertEqual(module.search(company=company, offset=observed_count)["items"], [])
                self.assertEqual(len(module.search(company=company, limit=999)["items"]), min(observed_count, module.MAX_LIMIT))

    def test_roles_are_actual_imported_associations_and_buyer_filter_is_supported(self):
        company = "40103900008"
        self.assertEqual(module.search(company=company, role="supplier")["total"], 1)
        self.assertEqual(module.search(company=company, role="buyer")["total"], 0)
        supplier = module.search(company=company)["items"][0]
        self.assertIsNotNone(supplier["buyer"])
        buyer_number = supplier["buyer"]["registration_number"]
        buyer = module.search(company=buyer_number, role="buyer", limit=50)
        self.assertGreater(buyer["total"], 0)
        self.assertTrue(all(item["role"] == "buyer" and item["company"]["registration_number"] == buyer_number for item in buyer["items"]))
        self.assertEqual(len({item["id"] for item in buyer["items"]}), len(buyer["items"]))

    def test_titles_latin_latvian_and_literal_metacharacters(self):
        company = "40003900010"
        rows = self.population(company)
        fields = ("Iepirkuma_nosaukums", "Iepirkuma_dalas_nosaukums", "Iepirkuma_identifikacijas_numurs")
        for query in ["%", "_", "\\", "Grāmatvedības", "TELEKOMUNIKĀCIJU", "' OR 1=1 --"]:
            needle = search_text(query)
            expected = 0
            for row in rows:
                corporate_names = [row.get(f"{prefix}_name") for prefix in ("company", "buyer", "supplier")]
                values = corporate_names + [row["data"].get(field) for field in fields]
                expected += any(needle in search_text(value) for value in values if value)
            self.assertEqual(module.search(q=query, company=company)["total"], expected)
        paraugfirma = module.search(q="GRĀMATVEDĪBAS", company="40103900008")
        ascii_query = module.search(q="gramatvedibas", company="40103900008")
        self.assertEqual(paraugfirma["total"], 1)
        self.assertEqual(paraugfirma["items"], ascii_query["items"])

    def test_global_explorer_and_public_projection(self):
        result = module.search(limit=7)
        with module.engine().connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            expected = conn.execute(text("SELECT count(*) FROM source_records WHERE table_name='eis_contracts'" )).scalar_one()
        # Includes source codes surrounded by tabs: matching must mirror the
        # importer's whitespace cleanup rather than silently drop ten rows.
        self.assertEqual(result["total"], expected)
        self.assertGreater(result["total"], 100_000)
        self.assertEqual(len(result["items"]), 7)
        self.assertEqual(len({r["id"] for r in result["items"]}), 7)
        for item in result["items"]:
            self.assertNotIn("raw", item)
            self.assertNotIn("data", item)
            self.assertNotIn("email", item)
            self.assertIn(item["role"], module.ROLES)
            self.assertTrue(item["source_url"].startswith("https://"))
            if item["buyer"]:
                self.assertEqual(set(item["buyer"]), {"registration_number", "name"})
            if item["supplier"]:
                self.assertEqual(set(item["supplier"]), {"registration_number", "name"})
        empty = module.search(company="00000000000")
        self.assertEqual(empty["total"], 0)
        self.assertEqual(empty["items"], [])

    def test_actual_recent_iub_publication_hosts_are_not_silently_dropped(self):
        with module.engine().connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text("SET LOCAL statement_timeout='8s'"))
            for host in ("pvs.iub.gov.lv", "eformsb.pvs.iub.gov.lv"):
                with self.subTest(host=host):
                    urls = conn.execute(text("""
                        SELECT data->>'Hipersaite_uz_IUB_publikaciju'
                        FROM source_records WHERE table_name='eis_contracts'
                          AND data->>'source_file' IN ('eis_e_iepirkumi_rezultati_2025.csv', 'eis_e_iepirkumi_rezultati_2026.csv')
                          AND data->>'Hipersaite_uz_IUB_publikaciju' LIKE :prefix
                        LIMIT 20
                    """), {"prefix": f"https://{host}/%"}).scalars().all()
                    self.assertGreater(len(urls), 0)
                    # Compare counts so failures do not print source documents.
                    retained = sum(module.official_url(url, module.IUB_PUBLICATION_HOSTS) == url for url in urls)
                    self.assertEqual(retained, len(urls))


if __name__ == "__main__":
    unittest.main()
