"""
Safety filter for recommendation text.

AutoMend never executes repair commands. Recommendations are text for a human.
This filter additionally removes potentially destructive commands from any
recommendation (LLM- or rule-generated) and flags the finding for human review,
so a copied command cannot cause data loss without a person deciding to run it.
"""

from __future__ import annotations

import re
from typing import List, Tuple

DESTRUCTIVE_PATTERNS = [
    r"\bformat\s+[a-z]:", r"\bdiskpart\b", r"\bclean\s+all\b", r"\brm\s+-[a-z]*r[a-z]*f?\b",
    r"\bdel\s+/[sq]", r"\brmdir\s+/s\b", r"\brd\s+/s\b", r"\breg\s+delete\b", r"\bbcdedit\b",
    r"\bcipher\s+/w\b", r"\bmkfs(\.\w+)?\b", r"\bdd\s+if=", r"\bchkdsk\b[^\n]*\s/[rfx]\b",
    r"\bRemove-Item\b[^\n]*-Recurse", r"\bClear-Disk\b", r"\bFormat-Volume\b", r"\bInitialize-Disk\b",
    r"\bvssadmin\s+delete\b", r"\bwmic\s+shadowcopy\s+delete\b", r"\bsystemreset\b",
]
_RX = re.compile("|".join(DESTRUCTIVE_PATTERNS), re.IGNORECASE)
REMOVED = "[removed: potentially destructive command; requires explicit human review]"


def filter_actions(actions: List[str]) -> Tuple[List[str], bool]:
    """Return (safe_actions, flagged)."""
    out, flagged = [], False
    for a in actions:
        if _RX.search(a or ""):
            out.append(REMOVED)
            flagged = True
        else:
            out.append(a)
    return out, flagged
