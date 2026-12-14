from __future__ import annotations

from dataclasses import dataclass, field, fields

PROPERTY_TYPES = ("flat", "house", "plot", "commercial")
KINDS = ("sale", "rent")


@dataclass
class Listing:
    type: str
    kind: str
    locality: str
    id: int | None = None
    title: str | None = None
    price: int | None = None
    area_sqft: float | None = None
    land_area_sqft: float | None = None
    bhk: int | None = None
    floor: int | None = None
    maintenance: int | None = None
    project: str | None = None
    builder: str | None = None
    rera_no: str | None = None
    possession: str | None = None  # "ready" | "under_construction"
    furnishing: str | None = None
    road_width_ft: float | None = None
    land_type: str | None = None
    approved_layout: bool | None = None
    corner: bool | None = None
    frontage: bool | None = None
    subtype: str | None = None  # commercial: shop | office | showroom
    pre_leased_rent: int | None = None
    lat: float | None = None
    lng: float | None = None
    first_seen: str | None = None
    last_seen: str | None = None
    price_note: str | None = None

    @classmethod
    def column_names(cls) -> list[str]:
        return [f.name for f in fields(cls)]

    @classmethod
    def from_row(cls, row) -> "Listing":
        return cls(**{k: row[k] for k in row.keys() if k in cls.column_names()})


@dataclass
class Result:
    total: float
    grade: str
    components: dict[str, float] = field(default_factory=dict)
    rejected_reason: str | None = None
    why: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    extras: dict = field(default_factory=dict)
