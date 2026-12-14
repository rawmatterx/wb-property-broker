from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Area:
    name: str
    lat: float
    lng: float
    radius_km: float = 1.5
    aliases: list[str] = field(default_factory=list)
    bank: str = "east"  # side of the Hooghly; rent comps are not borrowed across the river


@dataclass
class Config:
    root: Path
    areas: list[Area]
    settings: dict
    transit: dict
    infra: dict
    market_value: dict
    costs: dict
    waterlogging: dict
    builders: dict = field(default_factory=dict)

    def area(self, name: str) -> Area | None:
        key = name.strip().lower()
        for a in self.areas:
            if a.name.lower() == key or key in (x.lower() for x in a.aliases):
                return a
        return None


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


def load_config(root: Path) -> Config:
    root = Path(root)
    c = root / "config"
    areas = [Area(**a) for a in _load(c / "areas.yaml").get("areas", [])]
    return Config(
        root=root,
        areas=areas,
        settings=_load(c / "settings.yaml"),
        transit=_load(c / "transit.yaml"),
        infra=_load(c / "infra.yaml"),
        market_value=_load(c / "market_value.yaml"),
        costs=_load(c / "costs.yaml"),
        waterlogging=_load(c / "waterlogging.yaml"),
        builders=_load(c / "builders.yaml"),
    )
