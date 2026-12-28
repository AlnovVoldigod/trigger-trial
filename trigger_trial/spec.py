"""The rule schema a reader fills in, plus the checks that keep readers and repairs honest."""
import re
from typing import Generic, Literal, TypeVar, get_args

from pydantic import BaseModel

T = TypeVar("T")


class Rule(BaseModel, Generic[T]):
    value: T
    basis: Literal["stated", "silent"]  # silent: the quote governs the quantity but does not settle it
    quote: str


class Point(BaseModel):
    lon: float  # degrees east, so negative here
    lat: float


class Box(BaseModel):
    number: int
    vertices: list[Point]
    min_cp1: float
    min_cp2: float


class Spec(BaseModel):
    principal_usd: Rule[float]
    start_pct: Rule[float]
    full_pct: Rule[float]
    combine_boxes: Rule[Literal["sum_capped_at_100", "highest_box"]]
    pressure_locations: Rule[Literal["reported_points_and_crossings", "reported_points"]]
    crossing_distance: Rule[Literal["great_circle", "plain_degrees"]]
    calculated_pressure_precision: Rule[Literal["unrounded", "nearest_mb", "down_to_mb", "up_to_mb"]]
    box_edge: Rule[Literal["inside", "outside"]]
    level_one_test: Rule[Literal["at_or_below", "below"]]
    box_percentage_precision: Rule[Literal["unrounded", "nearest_whole_percent"]]
    payout_rate_precision: Rule[Literal["unrounded", "three_decimals_percent", "whole_percent"]]
    boxes: list[Box]


class Repair(BaseModel):
    action: Literal["change_convention", "use_other_reading", "no_supported_alternative"]
    target: str     # convention name, or the id of a disputed item
    new_value: str  # one of the listed options; empty for the other two actions
    basis: Literal["stated", "silent"]
    quote: str
    reasoning: str


def _options(field):
    args = get_args(field.annotation.model_fields["value"].annotation)
    return args if args and all(isinstance(a, str) for a in args) else None


CONVENTIONS = {name: o for name, f in Spec.model_fields.items()
               if isinstance(f.annotation, type) and issubclass(f.annotation, Rule) and (o := _options(f))}
RULES = [*CONVENTIONS, "principal_usd", "start_pct", "full_pct"]


class Invalid(ValueError):
    """The model's answer broke a rule that code enforces."""


def _plain(text):
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"), ("—", "-")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def require_quote(quote, clauses, where):
    if len(_plain(quote)) < 8 or _plain(quote) not in _plain(clauses):
        raise Invalid(f"{where}: quote is not verbatim clause text")


def _cross(a, b, c):
    return (b.lon - a.lon) * (c.lat - a.lat) - (b.lat - a.lat) * (c.lon - a.lon)


def validate(spec, clauses):
    for name in RULES:
        require_quote(getattr(spec, name).quote, clauses, name)
    numbers = [b.number for b in spec.boxes]
    if not numbers or len(set(numbers)) != len(numbers):
        raise Invalid("boxes: empty or duplicate numbers")
    for b in spec.boxes:
        v, n = b.vertices, len(b.vertices)
        turns = [_cross(v[i], v[(i + 1) % n], v[(i + 2) % n]) for i in range(n)] if n >= 3 else []
        if not turns or not (all(t > 0 for t in turns) or all(t < 0 for t in turns)):
            raise Invalid(f"box {b.number}: vertices are not a convex outline in order")
        if not b.min_cp1 > b.min_cp2 > 0:
            raise Invalid(f"box {b.number}: Min CP1 must be above Min CP2")


def disagreements(a, b, corner_tolerance=0.03):
    """Everything two readers read differently, as {id: {a, b}}. Corners within the tolerance agree."""
    out = {n: {"a": getattr(a, n).value, "b": getattr(b, n).value}
           for n in RULES if getattr(a, n).value != getattr(b, n).value}
    A, B = {x.number: x for x in a.boxes}, {x.number: x for x in b.boxes}
    for n in sorted(A.keys() | B.keys()):
        if n not in A or n not in B:
            out[f"box_{n}"] = {"a": n in A, "b": n in B}
            continue
        for level in ("min_cp1", "min_cp2"):
            if getattr(A[n], level) != getattr(B[n], level):
                out[f"box_{n}.{level}"] = {"a": getattr(A[n], level), "b": getattr(B[n], level)}
        near = lambda p, q: abs(p.lon - q.lon) <= corner_tolerance and abs(p.lat - q.lat) <= corner_tolerance
        va, vb = A[n].vertices, B[n].vertices
        if len(va) != len(vb) or not all(any(near(p, q) for q in vb) for p in va):
            out[f"box_{n}.vertices"] = {"a": [p.model_dump() for p in va], "b": [p.model_dump() for p in vb]}
    return out


def with_convention(spec, name, value):
    new = spec.model_copy(deep=True)
    getattr(new, name).value = value
    return new


def take_from(spec, other, item):
    """Copy one disputed item from the other reader."""
    new = spec.model_copy(deep=True)
    if not item.startswith("box_"):
        setattr(new, item, getattr(other, item).model_copy(deep=True))
        return new
    number, _, part = item[4:].partition(".")
    theirs = next((b for b in other.boxes if b.number == int(number)), None)
    if part:
        setattr(next(b for b in new.boxes if b.number == int(number)), part, getattr(theirs, part))
    else:
        new.boxes = [b for b in new.boxes if b.number != int(number)] + ([theirs] if theirs else [])
    return new


def apply_repair(spec, other, open_items, repair, clauses, tried):
    """Return the repaired spec, or raise Invalid. A repair can never introduce a number of its own."""
    if (repair.target, repair.new_value) in tried:
        raise Invalid("this change was already tried")
    require_quote(repair.quote, clauses, "repair")
    if repair.action == "use_other_reading":
        if other is None or repair.target not in open_items:
            raise Invalid("target is not a disputed item")
        return take_from(spec, other, repair.target)
    if repair.target not in CONVENTIONS or repair.new_value not in CONVENTIONS[repair.target]:
        raise Invalid("target or value is not in the allowed list")
    if getattr(spec, repair.target).value == repair.new_value:
        raise Invalid("this is already the current reading")
    new = with_convention(spec, repair.target, repair.new_value)
    rule = getattr(new, repair.target)
    rule.basis, rule.quote = repair.basis, repair.quote
    return new
