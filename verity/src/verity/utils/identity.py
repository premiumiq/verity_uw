"""Actor-identity resolution for Studio-driven actions.

Verity does not yet have per-user authentication; OIDC is tracked as
a platform-wide dependency. Until that lands, Studio runs in
single-user mode (constitution Article X) and every audit-recordable
action needs a name to attribute work to.

This module is the single point of resolution. When real auth lands,
the implementation switches from "read an environment variable" to
"look the session up" — the call sites do not change.

Env var
-------
STUDIO_AUTHOR_NAME
    Free-form display name used as `approver_name` on every
    approval_record this process writes. If unset, the literal
    fallback string ``"single-user-mode"`` is returned so audit rows
    are never blank.
"""

from __future__ import annotations

import os

# The fallback is intentionally readable rather than a placeholder
# token; it shows up directly in the Studio history strip when no
# env var is set, so an audit reader can recognize it on sight.
_DEFAULT_ACTOR = "single-user-mode"


def get_studio_actor() -> str:
    """Return the display name used as the actor on Studio-driven writes.

    Reads ``STUDIO_AUTHOR_NAME`` from the environment. If unset OR
    set to an all-whitespace string, returns the documented default.
    """
    raw = os.environ.get("STUDIO_AUTHOR_NAME")
    if raw is None:
        return _DEFAULT_ACTOR
    trimmed = raw.strip()
    if not trimmed:
        return _DEFAULT_ACTOR
    return trimmed
