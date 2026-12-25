"""The single entry point for writing grades (screens, CSV and Excel all use it)."""


def save_grades(assessment, rows, user):
    """
    Save many grades of one assessment in a single transaction (#9).

    Contract for every caller: either all rows are saved or none. Rows must be
    validated here, because bulk_create/update skip Grade.clean() and signals.
    """
    raise NotImplementedError("save_grades() will be added with issue #9.")
