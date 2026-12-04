"""Map generation: the organizers' shape is reproduced, random specs always give playable maps."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from sim_harness import DEFAULT_PARAMS
from spicebot.rules.engine import World
from spicebot.sim.mapgen import ORGANIZER_GENERATION_FILE, GameMap, MapSpec, generate_map

REPO_ROOT = Path(__file__).resolve().parents[3]
ORGANIZER_CONFIG = json.loads((REPO_ROOT / ORGANIZER_GENERATION_FILE).read_text(encoding="utf-8"))["config"]


def check_playable(game_map: GameMap) -> None:
    store_ids = [s.id for s in game_map.stores]
    assert len(set(store_ids)) == len(store_ids)
    assert len({z.id for z in game_map.zones}) == len(game_map.zones)
    assert len({s.id for s in game_map.suppliers}) == len(game_map.suppliers)
    served: set[int] = set()
    for zone in game_map.zones:
        assert zone.population >= 10
        assert zone.store_ids, "a zone without stores has customers nobody can serve"
        assert len(set(zone.store_ids)) == len(zone.store_ids)
        assert set(zone.store_ids) <= set(store_ids)
        served.update(zone.store_ids)
    assert served == set(store_ids), "every store must serve at least one zone"
    assert all(s.capacity >= 10 and s.owner is None for s in game_map.stores)
    assert all(s.price >= 1 and s.capacity >= 1 and s.used == 0 for s in game_map.suppliers)


def test_organizers_spec_is_read_from_their_file_and_scales_with_players() -> None:
    spec = MapSpec.from_organizers(8)
    cfg = ORGANIZER_CONFIG
    assert spec.stores_per_player == cfg["storesPerPlayer"]
    assert spec.population_per_player == cfg["populationPerPlayer"]
    assert spec.supplier_count == cfg["supplierCount"]
    assert spec.two_zone_share == pytest.approx(cfg["zonesPerStoreDistribution"]["2"] / 100)
    assert spec.min_stores_per_zone == (1 if cfg["allowZoneMonopoly"] else 2)

    for players in (2, 8, 21):
        scaled = MapSpec.from_organizers(players)
        game_map = generate_map(scaled, random.Random(players))
        check_playable(game_map)
        assert len(game_map.stores) == players * cfg["storesPerPlayer"]
        assert len(game_map.suppliers) == cfg["supplierCount"]
        # Zone populations vary around the mean, so the total stays within the variation limit.
        target = players * cfg["populationPerPlayer"]
        limit = cfg["populationVariationLimitPercent"] / 100
        assert target * (1 - limit) - 10 * len(game_map.zones) <= game_map.population
        assert game_map.population <= target * (1 + limit) + 10 * len(game_map.zones)
        assert all(len(z.store_ids) >= scaled.min_stores_per_zone for z in game_map.zones)


def test_supply_is_sized_from_population_and_split_in_proportion_to_price() -> None:
    spec = MapSpec.from_organizers(8)
    game_map = generate_map(spec, random.Random(7))
    total = sum(s.capacity for s in game_map.suppliers)
    expected = game_map.population * spec.generator_demand_per_customer * spec.supplier_capacity_multiplier
    assert total == pytest.approx(expected, abs=len(game_map.suppliers))  # one rounding per supplier
    price_sum = sum(s.price for s in game_map.suppliers)
    for s in game_map.suppliers:
        assert s.capacity == pytest.approx(expected * s.price / price_sum, abs=1)
        assert abs(s.price - spec.base_price) <= spec.base_price * spec.supplier_price_variation + 1


def test_share_of_two_zone_stores_matches_the_spec_on_average() -> None:
    spec = MapSpec.from_organizers(20)
    doubles = stores = 0
    for seed in range(60):
        game_map = generate_map(spec, random.Random(seed))
        memberships = sum(len(z.store_ids) for z in game_map.zones)
        doubles += memberships - len(game_map.stores)
        stores += len(game_map.stores)
    assert doubles / stores == pytest.approx(spec.two_zone_share, abs=0.03)


def test_same_seed_same_map_and_different_seed_different_map() -> None:
    spec = MapSpec.from_organizers(8)
    assert generate_map(spec, random.Random(3)) == generate_map(spec, random.Random(3))
    assert generate_map(spec, random.Random(3)) != generate_map(spec, random.Random(4))


@pytest.mark.parametrize("seed", range(40))
def test_randomized_specs_always_give_a_playable_map(seed: int) -> None:
    rng = random.Random(seed)
    spec = MapSpec.from_organizers(rng.randint(2, 30)).randomized(rng)
    game_map = generate_map(spec, rng)
    check_playable(game_map)
    zones, stores, suppliers = game_map.fresh(DEFAULT_PARAMS.initial_rating)
    world = World(
        DEFAULT_PARAMS,
        playing_ticks=3,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances={"A": 1000},
    )
    while not world.finished:
        world.step()


def test_fresh_copies_are_independent_of_the_map() -> None:
    game_map = generate_map(MapSpec.from_organizers(4), random.Random(1))
    _, stores, suppliers = game_map.fresh(3.0)
    stores[0].owner, stores[0].stock, suppliers[0].used = "A", 5, 9
    _, again, suppliers_again = game_map.fresh(3.0)
    assert again[0].owner is None and again[0].stock is None and again[0].rating == 3.0
    assert suppliers_again[0].used == 0 and game_map.stores[0].owner is None


def test_missing_organizer_file_is_reported_clearly(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="generator settings"):
        MapSpec.from_organizers(8, repo_root=tmp_path)
