"""Backend-neutral sparse domains for the first ReEDS optimization slice."""

from dataclasses import dataclass

CapacityKey = tuple[str, str, str, int]
BalanceKey = tuple[str, str, str, int]
GenerationKey = tuple[str, str, str, str, str, int]


def _unique_keys(name, keys, arity):
    if not isinstance(keys, tuple):
        raise ValueError(f"{name} keys must be an immutable tuple")
    for key in keys:
        if (
            not isinstance(key, tuple)
            or len(key) != arity
            or any(not isinstance(label, str) or not label for label in key[:-1])
            or type(key[-1]) is not int
        ):
            raise ValueError(f"Malformed key in {name}: {key!r}")
    unique = frozenset(keys)
    if len(unique) != len(keys):
        raise ValueError(f"Duplicate keys in {name}")
    return unique


@dataclass(frozen=True)
class PreparedDomains:
    """Active keys for a single-year deterministic generation slice."""

    existing_capacity: tuple[CapacityKey, ...]
    new_capacity: tuple[CapacityKey, ...]
    investment: tuple[CapacityKey, ...]
    generation: tuple[GenerationKey, ...]
    balance: tuple[BalanceKey, ...]

    def validate(self, year: int, demand_keys: tuple[BalanceKey, ...]) -> None:
        """Reject incomplete, duplicate or out-of-domain keys before model construction."""
        if type(year) is not int:
            raise ValueError("The modeled year must be an integer")

        existing = _unique_keys("existing capacity", self.existing_capacity, 4)
        new = _unique_keys("new capacity", self.new_capacity, 4)
        investment = _unique_keys("investment", self.investment, 4)
        generation = _unique_keys("generation", self.generation, 6)
        balance = _unique_keys("balance", self.balance, 4)
        demand = _unique_keys("demand", demand_keys, 4)

        if existing & new:
            raise ValueError("Existing and new capacity domains overlap")
        if investment != new:
            raise ValueError("Investment keys must match the new capacity domain")
        if demand != balance:
            raise ValueError("Demand keys must match the balance domain")
        if len({scenario for scenario, _, _, _ in balance}) != 1:
            raise ValueError("The balance domain must contain exactly one scenario")

        regions = {region for _, region, _, _ in balance}
        if len(regions) != 1:
            raise ValueError("The balance domain must contain exactly one region")

        capacity = existing | new
        if any(region not in regions for _, _, region, _ in capacity):
            raise ValueError("A capacity key references a region outside the balance domain")
        if any(key[-1] != year for key in capacity | balance):
            raise ValueError("Capacity and balance keys must use the modeled year")
        for scenario, technology, vintage, region, period, modeled_year in generation:
            if (technology, vintage, region, modeled_year) not in capacity:
                raise ValueError("A generation key references missing capacity")
            if (scenario, region, period, modeled_year) not in balance:
                raise ValueError("A generation key references a missing balance")
