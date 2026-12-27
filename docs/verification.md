# Local verification

The seeded SQLite database contains 106 accounts, 100 fictional students, 8 courses across two terms, 11 outcomes, 536 enrollments and 1,477 grade records. The demo seed was rerun against the same database. The table inventory and allocated page sizes were obtained with [database_stats](database-statistics.tsv) using the bundled Python 3.12 SQLite build.

Django migrations, system checks and migration consistency passed. Ruff and dependency checks also passed. Django's test runner verified login and course scope, the exact Decimal reference, missing/zero/unpublished handling, normalization, retakes, contribution weights, duplicate enrollment prevention, rejected mapping and grade values, grade edits and publication, stale revision rejection, atomic rollback, XLSX preview and commit, invalid CSV rows, simulation isolation, PDF scope and syllabus review.

Edge was driven through Playwright on desktop and at 390px width. The checks covered real template rendering, form submissions, four role logins, the fall-term PO 1 reference, gradebook roster search, department analytics, PDF generation, mobile drawer keyboard dismissal and dark theme. The original SQLite browser check used in-process Django HTTP handling. The follow-up ran all four Python Playwright scenarios against the PostgreSQL-backed application over real local HTTP using Edge. The locally generated personal report was rendered and reviewed.

## PostgreSQL 17.12 verification

The same application migrated and seeded successfully on a standalone, loopback-only PostgreSQL 17.12 instance on Windows. The synthetic seed used the same 100 students and 8 courses as the SQLite demo. The PostgreSQL test database executed all 20 pytest-django tests, including two integration tests with separate database connections. PostgreSQL reported the competing connection blocked by the first writer in both cases. After the first commit, the stale update or duplicate insertion was rejected, leaving one grade and one successful audit event. The server reported READ COMMITTED isolation.

After refreshing statistics with ANALYZE, `python manage.py explain_outcomia` captured [three executed plans](postgresql-query-plans.txt) and `python manage.py database_stats` captured [PostgreSQL relation sizes](postgresql-database-statistics.tsv). On this seed, the roster index scan returned 67 enrollments, the assessment index scan returned 62 published grades, and the scoring query used the grade enrollment index and returned 125 grades. PostgreSQL scanned the small joined user or assessment tables sequentially. These development measurements represent a single sample on a small synthetic dataset.

## Measured line coverage

Pytest-cov measured 90.31% line coverage (783 of 867) and 75.98% branch coverage (193 of 254), excluding tests and generated migrations. The combined report is 87%. These measurements are from the local PostgreSQL run.

## Remaining verification

- Docker Compose v5.8.1 accepted the configuration with `config --quiet`. The build and startup attempt failed because the host has no Docker Engine API named pipe. Container runtime and deployment still require a Docker-enabled host.
- GitHub workflow runs, actual team member contributions, sprint history, printed report scale and deployment approval require the team's repository and evidence.
- Reviewed assessment-to-learning-outcome mappings can be added to the live offering from the syllabus review. Tests cover role authorization, successful application, repeated application, and rollback when a weight conflicts with the live matrix.
- Course analytics show a measured score distribution and threshold support list. Interactive external charting, OCR, external integrations, and a deployment to a hosting environment remain outside the verified local result.




