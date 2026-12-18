"""C · recovery services used by HTTP routes and the Notification gateway. STUB.

Signatures are the contract; C replaces the bodies.
"""

from ..core.errors import ApiError


def _pending(name):
    raise ApiError(503, "feature_pending", f"{name} arrives with the recovery merge.", retryable=False)


def validate_draft(owner_id, draft_id, version):
    """→ {missing: [field], recap: str, normalized: dict}"""
    _pending("Draft validation")


def create_case(owner_id, body, key, draft_id=None):
    _pending("Case creation")


def case_summary(owner_id, case_id):
    _pending("Case summary")


def review_sighting(owner_id, sighting_id, body, key):
    _pending("Sighting review")


def update_case(owner_id, case_id, body, key):
    _pending("Case update")
