"""Read-only queries behind the reports."""


def refresh_po_scores():
    """
    Refresh the precomputed PO scores (#40).

    Scores are still computed on every request, so there is nothing to refresh yet.
    """
