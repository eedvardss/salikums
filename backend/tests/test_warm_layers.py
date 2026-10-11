def test_lad_plan_requests_one_tile_per_metatile_and_only_where_addresses_are():
    from atlas import warm_layers

    # Two addresses in the same zoom-12 tile, one far away.
    points = [(24.1052, 56.9496), (24.1060, 56.9500), (26.5, 56.0)]
    urls = warm_layers.lad_urls(points, kinds=("fieldBlocks",))
    z12 = [u for u in urls if "/fieldBlocks/12/" in u]
    z13 = [u for u in urls if "/fieldBlocks/13/" in u]
    assert len(z12) == 2 and len(z13) == 2  # one block per occupied zoom-12 tile, twice
    x, y = warm_layers.tile_of(24.1052, 56.9496, 12)
    assert any(f"/12/{x - x % 2}/{y - y % 2}.png" in u for u in z12)
    assert any(f"/13/{2 * x}/{2 * y}.png" in u for u in z13)
    assert warm_layers.lad_urls(points, kinds=("fieldBlocks",), stored=lambda *key: True) == []
