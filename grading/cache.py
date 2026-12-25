"""
Cache invalidation hooks for PO profiles (#19).

Nothing is cached yet, so both functions do nothing. Callers use them from the
start, inside transaction.on_commit(), and need no change once the cache exists.
"""


def invalidate_students(student_ids):
    """Call after grades of these students change."""


def invalidate_department(department_id):
    """Call after LO, PO or contribution weights of a department change."""
