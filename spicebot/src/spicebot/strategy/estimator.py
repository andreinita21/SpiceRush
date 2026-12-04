"""Learning the demand curve from our own sales.

The server does not publish how much a customer wants (``demandPerCustomer``) nor where demand
vanishes (``demandElasticityK``). The documented defaults are only a belief; if the organizers
changed them, a bot that trusts the defaults prices above what anybody pays, or orders goods that
nobody buys (docs/EXPERIMENTS.md, E12). Our own sales reveal both numbers.

Per customer, demand is linear in price: ``units / customers = a * (1 - price / r)`` with
``a = demandPerCustomer`` and ``r`` the reservation price. What one store-tick tells us depends
on how it ended:

* goods were left on the shelf: an exact point of the line;
* the shelf sold out: demand was *at least* that much, a lower bound. It is used only while it
  contradicts the current estimate, like an active constraint;
* nothing sold although goods were there: the reservation price is not above that price.

Two exact points at clearly different prices fix the line (:attr:`DemandEstimator.identified`).
Until then only the level ``a`` is fitted and the believed reservation price is kept, corrected by
the bounds above.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class _Point:
    price: float
    weight: float  # customers behind the observation
    per_customer: float
    sold_out: bool


def _fit_line(points: list[_Point]) -> tuple[float, float] | None:
    """Weighted least squares for ``y = a - b * price``; ``(a, r = a / b)`` or ``None`` when the
    points do not describe a falling line."""
    w = sum(p.weight for p in points)
    if w <= 0:
        return None
    mean_p = sum(p.weight * p.price for p in points) / w
    mean_y = sum(p.weight * p.per_customer for p in points) / w
    sxx = sum(p.weight * (p.price - mean_p) ** 2 for p in points)
    if sxx <= 0:
        return None
    slope = sum(p.weight * (p.price - mean_p) * (p.per_customer - mean_y) for p in points) / sxx
    if slope >= 0:
        return None
    a = mean_y - slope * mean_p
    return (a, a / -slope) if a > 0 else None


def _fit_level(points: list[_Point], reservation: float) -> float | None:
    """Best ``a`` for a given reservation price: least squares on ``y = a * (1 - price / r)``."""
    num = den = 0.0
    for p in points:
        g = 1.0 - p.price / reservation
        if g > 0:
            num += p.weight * p.per_customer * g
            den += p.weight * g * g
    return num / den if den > 0 else None


@dataclass(slots=True)
class DemandEstimator:
    #: Beliefs to start from: units per customer at price zero, and the price nobody pays.
    prior_per_customer: float
    prior_reservation: float
    #: Two exact observations must lie at least twice this far apart in price (credits), or the
    #: equivalent spread over more observations, before the measured slope is trusted.
    min_spread: float
    max_points: int = 800

    _exact: list[_Point] = field(default_factory=list)
    _bounds: list[_Point] = field(default_factory=list)
    _lowest_unsold: float | None = None  # lowest price at which a stocked shelf sold nothing
    _highest_sold: float = 0.0
    observations: int = 0

    def observe(self, price: float, customers: float, sold: int, *, sold_out: bool) -> None:
        """One store-tick: ``sold`` units at ``price`` to a store with ``customers`` customers.
        ``sold_out`` means the shelf was emptied, so the true demand may have been higher."""
        if customers <= 0 or price <= 0:
            return
        if sold <= 0:
            if not sold_out:  # goods were on the shelf and nobody bought
                self._lowest_unsold = (
                    price if self._lowest_unsold is None else min(self._lowest_unsold, price)
                )
                self.observations += 1
            return
        self.observations += 1
        self._highest_sold = max(self._highest_sold, price)
        target = self._bounds if sold_out else self._exact
        target.append(_Point(price, customers, sold / customers, sold_out))
        if len(target) > self.max_points:
            del target[: len(target) - self.max_points]

    @property
    def identified(self) -> bool:
        """Whether leftover-stock sales at clearly different prices have been seen."""
        if len(self._exact) < 2:
            return False
        w = sum(p.weight for p in self._exact)
        mean_p = sum(p.weight * p.price for p in self._exact) / w
        sxx = sum(p.weight * (p.price - mean_p) ** 2 for p in self._exact)
        # Never shrinks as observations accumulate, unlike a variance would.
        return sxx / (w / len(self._exact)) >= 2.0 * self.min_spread**2 and _fit_line(self._exact) is not None

    def _capped(self, reservation: float) -> float:
        if self._lowest_unsold is not None and reservation > self._lowest_unsold > self._highest_sold:
            reservation = self._lowest_unsold  # nothing sold there: it cannot be higher
        return max(reservation, self._highest_sold * 1.01, 1e-6)

    def estimate(self) -> tuple[float, float]:
        """(units per customer at price zero, reservation price) given everything seen so far."""
        a, r = self.prior_per_customer, self._capped(self.prior_reservation)
        measured = self.identified
        points = list(self._exact)
        for _ in range(3):
            if measured:
                fitted = _fit_line(points)
                if fitted is not None:
                    a, r = fitted[0], self._capped(fitted[1])
            elif points:
                if r <= max(p.price for p in points):
                    r = self._capped(max(p.price for p in points) * 1.25)  # sales the belief cannot explain
                level = _fit_level(points, r)
                if level is not None:
                    a = level
            # Sold-out shelves that the estimate cannot explain join the fit as if they were exact.
            binding = [b for b in self._bounds if b.per_customer > a * max(0.0, 1.0 - b.price / r) * 1.02]
            if len(points) == len(self._exact) + len(binding):
                break
            points = [*self._exact, *binding]
        a = min(max(a, self.prior_per_customer / 50.0), self.prior_per_customer * 50.0)
        return a, r
