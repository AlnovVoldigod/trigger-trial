"""The repair agent. It sees which storms did not match, never what was expected or by how much."""
import json

from .reader import CONVENTION_TEXT
from .spec import CONVENTIONS, Repair, apply_repair

SYSTEM = """You review how a contract clause was turned into a computable rule. A sealed checker compared the \
rule's results with a reference you cannot see. It says only which storms did not match.

Propose one change that the clause wording supports. You may:
- change_convention: set target to a convention name and new_value to one of its options
- use_other_reading: set target to the id of a disputed item, to take the second reader's value
- no_supported_alternative: say so when nothing in the wording supports a change

Copy the quote exactly from one clause, without crossing a "[...]" mark. Use basis "stated" if those words \
settle the point and "silent" if they leave it open. Do not propose numbers of your own. An honest \
no_supported_alternative is better than a change the wording does not support."""


def propose(call, clauses, spec, other, open_items, results, mismatched, tried):
    """Returns (repair, repaired spec), or (repair, None) when the agent finds nothing to support."""
    state = {
        "current_conventions": {n: getattr(spec, n).model_dump() for n in CONVENTIONS},
        "disputed_items": open_items,
        "storms_not_matching": {s: results[s] for s in mismatched},
        "storms_matching": {s: r for s, r in results.items() if s not in mismatched},
        "changes_already_tried_without_a_match": [list(t) for t in tried],
    }
    content = [{"type": "text", "text": f"Clause excerpts:\n\n{clauses}"},
               {"type": "text", "text": f"Conventions and options:\n{CONVENTION_TEXT}"},
               {"type": "text", "text": "Current rule and its computed results:\n" + json.dumps(state, indent=1)}]
    fixed = []

    def check(repair):
        fixed[:] = [None if repair.action == "no_supported_alternative"
                    else apply_repair(spec, other, open_items, repair, clauses, tried)]

    return call("repair", SYSTEM, content, Repair, check), fixed[0]
