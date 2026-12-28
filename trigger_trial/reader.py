"""Isolated readers. Input: clause excerpts and maps. They get no storm, no result and no reference."""
from concurrent.futures import ThreadPoolExecutor

from .spec import CONVENTIONS, Spec, disagreements, validate

GUIDE = {
    "combine_boxes": "how the percentages of several boxes crossed by one storm combine",
    "pressure_locations": "where a box's pressure is taken: reported track points, or also where the track enters and leaves the box",
    "crossing_distance": "how distance along the track is measured when interpolating",
    "calculated_pressure_precision": "precision of the Calculated Central Pressure when it is compared with the two levels",
    "box_edge": "whether a point exactly on a box outline counts as inside the box",
    "level_one_test": "whether a pressure exactly equal to Min CP1 pays",
    "box_percentage_precision": "precision of each box's percentage before the boxes are combined",
    "payout_rate_precision": "precision of the final Payout Rate",
}
CONVENTION_TEXT = "\n".join(f"- {n}: {GUIDE[n]}. Options: {', '.join(o)}" for n, o in CONVENTIONS.items())

SYSTEM = """You turn insurance contract wording into a rule that plain code will run. Work only from the \
documents given. Do not calculate or estimate any payout.

For every rule give:
- value: the reading most faithful to the text
- basis: "stated" if the quoted words settle it, "silent" if the text leaves it open
- quote: words copied exactly from one clause, without crossing a "[...]" mark. When the text is silent, \
quote the clause that governs the quantity."""

TASK = f"""Fill in the rule.

Conventions:
{CONVENTION_TEXT}

Numbers:
- principal_usd: the nominal amount the Payout Rate is applied to
- start_pct: the percentage a box pays when its pressure equals Min CP1
- full_pct: the percentage a box pays at or below Min CP2

Boxes: list every Named Storm Sub-Area. Map 1 gives the box numbers, Map 2 gives Min CP1 and Map 3 gives \
Min CP2. All three maps show the same boxes. For each box give the number, its corners in order around the \
outline (decimal degrees, longitude negative for west, measured against the latitude and longitude lines), \
min_cp1 and min_cp2."""


def document(clauses, images):
    blocks = [{"type": "text", "text": f"Clause excerpts:\n\n{clauses}"}]
    for i, data in enumerate(images, 1):
        blocks += [{"type": "text", "text": f"Map {i}"},
                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}]
    return blocks


def read(call, clauses, images, role="reader_a"):
    return call(role, SYSTEM, document(clauses, images) + [{"type": "text", "text": TASK}], Spec,
                check=lambda spec: validate(spec, clauses))


def read_twice(call, clauses, images):
    """Two separate requests with no shared context. Returns (A, B, their disagreements)."""
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda role: read(call, clauses, images, role), ("reader_a", "reader_b"))
    return a, b, disagreements(a, b)
