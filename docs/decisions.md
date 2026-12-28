# Architecture decisions

## ADR 1 — Server-rendered Django

Use a Django monolith and local CSS/JavaScript assets. The pilot can run offline after dependencies are installed. Django templates and form validation support straightforward auditing and keyboard access. PostgreSQL is the deployment target and SQLite is the Windows demo fallback.

## ADR 2 — Decimal weighted evidence

Normalize points before aggregating and carry full Decimal precision through each score. Store grade facts and mapping weights, then calculate on demand. Use a separate 1–5 course contribution at the cross-course stage. Keep missing data out of observed denominators and expose coverage.

## ADR 3 — Preview and atomic write

Grade import has a live preview bounded to one assessment with observed grade revisions. Commit rechecks scope and revisions under a transaction. Reviews of extracted syllabi persist independent version metadata and leave configured evidence unchanged.

## ADR 4 — Department scope

The pilot maps one PO catalog to each department. Department heads manage their own department. Instructors use teaching assignments for offering access. Students use their identity and enrollment as the source of report scope. The system administrator uses Django admin.
