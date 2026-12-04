"""Generate game maps shaped like the organizers' maps, and wildly different ones.

The organizers build maps with a generator whose settings for the bundled Default map are saved
in ``game-server/src/main/resources/config/generation.json``. :meth:`MapSpec.from_organizers`
reads those settings at run time (nothing is copied into this file) and scales them to any number
of teams. Relations checked against the Default map (docs/GAME_RULES.md, section 10):

  * stores = players x storesPerPlayer; population = players x populationPerPlayer;
  * zones hold about ``targetStoresPerZone`` stores; a share of stores serves two zones;
  * supplier prices vary around a base price; total supplier capacity =
    population x demandPerCustomer x supplierCapacityMultiplier, split in proportion to price;
  * shelf capacity is close to the population of the store's largest zone.

We do not have the generator itself, so this is a reconstruction: it reproduces those relations,
not the exact maps. :meth:`MapSpec.randomized` deliberately leaves that envelope, for testing how
strategies generalise.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, replace
from pathlib import Path

from spicebot.rules.engine import Store, Supplier, Zone

ORGANIZER_GENERATION_FILE = Path("game-server/src/main/resources/config/generation.json")


@dataclass(frozen=True, slots=True)
class MapSpec:
    players: int
    stores_per_player: float
    population_per_player: float
    target_stores_per_zone: float
    population_variation: float  # each zone's population deviates by up to this fraction from the mean
    two_zone_share: float  # share of stores that serve two zones
    supplier_count: int
    base_price: float
    supplier_price_variation: float
    generator_demand_per_customer: float  # the value the generator sizes supply with (not the game's)
    supplier_capacity_multiplier: float
    shelf_variation: float = (
        0.1  # shelf size deviates by up to this fraction from the largest zone's population
    )
    min_stores_per_zone: int = 2  # the organizers' generator disallows single-store zones

    @classmethod
    def from_organizers(cls, players: int, repo_root: Path | None = None) -> MapSpec:
        """The organizers' own generator settings, scaled to ``players`` teams."""
        root = repo_root or Path(__file__).resolve().parents[4]
        path = root / ORGANIZER_GENERATION_FILE
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))["config"]
        except (OSError, KeyError, ValueError) as exc:
            raise FileNotFoundError(
                f"cannot read the organizers' generator settings from {path}: {exc}"
            ) from exc
        shares = {int(k): float(v) for k, v in cfg["zonesPerStoreDistribution"].items()}
        total = sum(shares.values()) or 1.0
        prices = [float(p) for tiers in cfg["basePrices"].values() for p in tiers.values()]
        return cls(
            players=players,
            stores_per_player=float(cfg["storesPerPlayer"]),
            population_per_player=float(cfg["populationPerPlayer"]),
            target_stores_per_zone=float(cfg["targetStoresPerZone"]),
            population_variation=float(cfg["populationVariationLimitPercent"]) / 100.0,
            two_zone_share=sum(v for k, v in shares.items() if k >= 2) / total,
            supplier_count=int(cfg["supplierCount"]),
            base_price=sum(prices) / len(prices),
            supplier_price_variation=float(cfg["supplierVariationLimitPercent"]) / 100.0,
            generator_demand_per_customer=float(cfg["demandPerCustomer"]),
            supplier_capacity_multiplier=float(cfg["supplierCapacityMultiplier"]),
            min_stores_per_zone=1 if cfg.get("allowZoneMonopoly") else 2,
        )

    def randomized(self, rng: random.Random) -> MapSpec:
        """A spec far from the organizers' defaults: scarce or plentiful stores, tiny or huge zones,
        few or many suppliers, tight or loose supply, cheap or expensive goods."""
        return replace(
            self,
            stores_per_player=rng.choice((0.8, 1.0, 1.2, 1.5, 2.0, 3.0, 4.0)),
            population_per_player=self.population_per_player * rng.uniform(0.4, 2.5),
            target_stores_per_zone=rng.uniform(2.0, 7.0),
            population_variation=rng.uniform(0.0, 0.7),
            two_zone_share=rng.uniform(0.0, 0.6),
            supplier_count=rng.randint(1, 12),
            base_price=self.base_price * rng.choice((0.3, 0.5, 1.0, 1.0, 2.0, 5.0, 20.0)),
            supplier_price_variation=rng.uniform(0.0, 0.45),
            supplier_capacity_multiplier=rng.uniform(0.35, 2.0),
            shelf_variation=rng.uniform(0.0, 0.5),
        )


@dataclass(frozen=True, slots=True)
class GameMap:
    zones: tuple[Zone, ...]
    stores: tuple[Store, ...]
    suppliers: tuple[Supplier, ...]

    @property
    def population(self) -> int:
        return sum(z.population for z in self.zones)

    def fresh(self, initial_rating: float) -> tuple[list[Zone], list[Store], list[Supplier]]:
        """Independent copies ready to hand to a new :class:`~spicebot.rules.engine.World`."""
        return (
            [Zone(z.id, z.name, z.population, z.store_ids) for z in self.zones],
            [Store(s.id, s.name, s.capacity, None, initial_rating) for s in self.stores],
            [Supplier(s.id, s.name, s.price, s.capacity) for s in self.suppliers],
        )


def generate_map(spec: MapSpec, rng: random.Random) -> GameMap:
    n_stores = max(1, round(spec.players * spec.stores_per_player))
    second_zone = [rng.random() < spec.two_zone_share for _ in range(n_stores)]
    memberships = n_stores + sum(second_zone)
    n_zones = max(1, round(memberships / max(1.0, spec.target_stores_per_zone)))
    n_zones = min(n_zones, max(1, n_stores // max(1, spec.min_stores_per_zone)))
    if n_zones == 1:
        second_zone = [False] * n_stores

    # Home zones are dealt round-robin over a shuffled order so every zone gets its share of stores.
    order = list(range(n_stores))
    rng.shuffle(order)
    members: list[list[int]] = [[] for _ in range(n_zones)]
    home: dict[int, int] = {}
    for position, store_index in enumerate(order):
        zone_index = position % n_zones
        members[zone_index].append(store_index)
        home[store_index] = zone_index
    for store_index, has_second in enumerate(second_zone):
        if has_second:
            other = rng.choice([z for z in range(n_zones) if z != home[store_index]])
            members[other].append(store_index)

    mean_population = spec.players * spec.population_per_player / n_zones
    populations = [
        max(
            10,
            round(
                mean_population
                * (1.0 + rng.uniform(-spec.population_variation, spec.population_variation))
                / 10
            )
            * 10,
        )
        for _ in range(n_zones)
    ]
    zones = tuple(
        Zone(i + 1, f"Zone {i + 1}", populations[i], tuple(sorted(s + 1 for s in members[i])))
        for i in range(n_zones)
    )

    largest_zone: dict[int, int] = {}
    for zone in zones:
        for store_id in zone.store_ids:
            largest_zone[store_id] = max(largest_zone.get(store_id, 0), zone.population)
    stores = tuple(
        Store(
            i + 1,
            f"Store {i + 1}",
            max(
                10,
                round(
                    largest_zone.get(i + 1, round(mean_population))
                    * (1.0 + rng.uniform(-spec.shelf_variation, spec.shelf_variation))
                    / 10
                )
                * 10,
            ),
        )
        for i in range(n_stores)
    )

    count = max(1, spec.supplier_count)
    prices = [
        max(
            1,
            round(
                spec.base_price
                * (1.0 + rng.uniform(-spec.supplier_price_variation, spec.supplier_price_variation))
            ),
        )
        for _ in range(count)
    ]
    total_capacity = sum(populations) * spec.generator_demand_per_customer * spec.supplier_capacity_multiplier
    suppliers = tuple(
        Supplier(i + 1, f"Supplier {i + 1}", price, max(1, round(total_capacity * price / sum(prices))))
        for i, price in enumerate(prices)
    )
    return GameMap(zones, stores, suppliers)
