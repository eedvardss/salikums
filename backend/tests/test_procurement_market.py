import os

import pytest

from atlas.procurement import market


def test_cpv_prefix_is_two_to_five_digits():
    assert market._prefix(" 4523 ") == "4523"
    for bad in ("4", "452331", "45a", ""):
        with pytest.raises(ValueError):
            market._prefix(bad)


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local imported IUB awards"
)
def test_live_parts_count_once_and_suppliers_get_their_own_award_value():
    from datetime import date

    from sqlalchemy import text

    from atlas.core.db import engine

    result = market._overview("45000", date(2026, 12, 1))
    with engine().connect() as conn:
        parts, once = conn.execute(
            text("""SELECT count(*), sum(m) FROM (SELECT max(amount) FILTER (WHERE amount_kind = 'tender') AS m
                FROM procurement_awards WHERE cpv_code LIKE '45000%' AND year >= 2023 GROUP BY procedure_id, lot) p"""),
        ).one()
        own = {
            number: float(amount)
            for number, amount in conn.execute(
                text("""SELECT supplier_number, coalesce(sum(m), 0) FROM (
                        SELECT supplier_number, max(amount) FILTER (WHERE amount_kind = 'tender') AS m
                        FROM procurement_awards WHERE cpv_code LIKE '45000%' AND year >= 2023
                        GROUP BY supplier_number, procedure_id, lot) s GROUP BY 1""")
            )
        }
    # A part with awards in two years, or of two amount kinds, is still one part.
    assert result["total_parts"] == parts and result["total_amount"] == round(
        float(once or 0), 2
    )
    # A supplier is credited with its own award in a part, not with the part's largest contract.
    for supplier in result["suppliers"]:
        assert supplier["amount"] == round(own[supplier["registration_number"]], 2)
