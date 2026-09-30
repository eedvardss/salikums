from atlas.services import industry_label


def test_industry_label_requires_explicit_source_revision():
    assert industry_label("69.20") is None
    assert industry_label("69.20", "NACE 2") is None
    assert "grāmatvedības" in industry_label("69.20", "NACE 2.1")
