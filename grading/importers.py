"""CSV (and later Excel) grade importers built on top of save_grades()."""

import csv
import io
from decimal import Decimal, InvalidOperation

from .services import GradeRow, GradeSaveError, RowError, SaveResult, save_grades, validate_grade_rows

HEADER_NAMES = {"ogrenci_no", "öğrenci_no", "student_number", "ogrenci", "öğrenci", "no"}


def _decode_text(file_or_text) -> str:
    if isinstance(file_or_text, str):
        return file_or_text.lstrip("\ufeff")
    raw = file_or_text if isinstance(file_or_text, (bytes, bytearray)) else file_or_text.read()
    if isinstance(raw, str):
        return raw.lstrip("\ufeff")
    try:
        return bytes(raw).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise GradeSaveError([RowError(1, "", "Dosya UTF-8 biçiminde okunamadı.")]) from exc


def _detect_delimiter(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return ";" if ";" in line else ","
    return ","


def _parse_score(raw: str) -> Decimal:
    cleaned = raw.strip().replace(",", ".")
    if not cleaned:
        raise InvalidOperation("empty")
    value = Decimal(cleaned)
    if not value.is_finite():
        raise InvalidOperation("non-finite")
    return value


def parse_csv_grades(file_or_text) -> tuple[list[GradeRow], list[RowError]]:
    """Parse 'ogrenci_no,not' CSV accepting ',' or ';', decimal commas, and UTF-8 BOM."""
    text = _decode_text(file_or_text)
    delimiter = _detect_delimiter(text)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    rows: list[GradeRow] = []
    errors: list[RowError] = []
    saw_first_data = False

    for line_no, raw_row in enumerate(reader, start=1):
        if not any(cell.strip() for cell in raw_row):
            continue

        first_cell = raw_row[0].strip()
        if not saw_first_data and first_cell.lower() in HEADER_NAMES:
            saw_first_data = True
            continue
        saw_first_data = True

        if len(raw_row) < 2:
            errors.append(
                RowError(line_no, first_cell, "Satır 'ogrenci_no,not' biçiminde iki sütun içermelidir.")
            )
            continue

        raw_score = raw_row[1].strip()
        try:
            score = _parse_score(raw_score)
        except InvalidOperation:
            errors.append(RowError(line_no, first_cell, f"Geçersiz not değeri: '{raw_score}'."))
            continue

        rows.append(GradeRow(row_number=line_no, student_number=first_cell, score=score))

    return rows, errors


def import_csv_grades(assessment, file_or_text, user) -> SaveResult:
    """Parse a CSV file and save all grades atomically through save_grades()."""
    rows, parse_errors = parse_csv_grades(file_or_text)
    if not rows and not parse_errors:
        raise GradeSaveError([RowError(1, "", "CSV dosyasında içe aktarılacak not bulunamadı.")])

    if parse_errors:
        _, domain_errors = validate_grade_rows(assessment, rows)
        combined = sorted(parse_errors + domain_errors, key=lambda e: e.row_number)
        raise GradeSaveError(combined)

    return save_grades(assessment, rows, user)
