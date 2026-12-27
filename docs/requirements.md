# Requirements traceability

| ID | Source and classification | Implementation | Acceptance and verification |
|---|---|---|---|
| A1 | Brief pp. 1, 22; Guidelines pp. 2–3, 9. Academic requirement | Django application | Persist individual outcomes across courses using authenticated records. |
| A2 | Brief pp. 2, 5–20; Guidelines pp. 4–7. Academic requirement | Demo catalog and calculation service | All 11 outcomes; 90/80 reference grades display 86.0, 82.9, 85.0, 82.9. |
| A3 | Guidelines p. 8. Open design decisions | Department heads maintain catalog; assigned instructors manage offering evidence; students read published personal results | Verify server-side scope for each role. |
| A4 | Guidelines pp. 9, 11–19 and Report Format pp. 1–2. Team submission requirements | Two report drafts | Same four-person GitHub team, team header, six sections per report, figures and code at 125%, printed reports for final demo. Actual contributions and runs require team evidence. |
| A5 | Brief pp. 3–4 and Guidelines pp. 9–11. Assessment context | Demo guide and report drafts | Final project is 40% per course. Separate evaluation of engineering process and data systems. Syllabus component weights are separate from outcome weights. |
| P1 | User request. Product requirements | Role dashboards, course/grade management, scoped reports | Verify role logins, create and map an assessment, enter and publish grades, inspect breakdown. |
| P2 | User request; Guidelines p. 10 presents examples. Enhancements | Grade import, simulation, reports, syllabus review and curriculum coverage | Verify invalid import rollback, simulation isolation, PDF authorization and syllabus review. |
| P3 | User request. Engineering requirements | Constraints, transactions, CI, Docker, statistics, diagrams and test suite | Run checks and tests, capture actual evidence, disclose unavailable measurements. |

## Decisions

The Brief pp. 13–15 shows integer intermediate results (86, 82) and final results (84, 82). Guidelines p. 6 displays one decimal. The implementation uses Decimal throughout and rounds only for display. LO2's incoming weights total 140%. Cross-course weights apply once, after course PO aggregation. Missing scores are excluded from the observed denominator and shown with coverage. A true zero remains observed. Retakes use the latest offering by default, with an all-attempts setting. Grades on versioned offerings stay attached to the evidence under which they were entered.

## Implementation sequence

Build the schema and reference calculation first, then role workflows, imports and reports, and finally run verification and record delivery evidence.

## Acceptance and coverage by workflow

| Workflow | Evidence in repository | Acceptance status |
|---|---|---|
| Student profile and privacy | Dashboard, term selection, radar, score table, nested evidence, anonymized peer means | Django and Edge checks passed. Private grade routes use the signed-in student. |
| Teaching workspace | Roster, assessment and LO editors, two mapping matrices, gradebook, publication, syllabus review, support list | Django and Edge checks passed for selected workflows. Mapping validation is live. Student evidence updates after successful configuration saves. |
| Department workspace | Courses, terms, offerings, assignments, enrollments, thresholds, comparisons, contribution heatmap, PDF and scoped activity | Django analytics and PDF checks passed. Admin and head workflows were exercised in Edge. |
| Imports | Column selection, row errors, preview token, revision checks, transaction and history | Rejected CSV and committed XLSX tested. The grade service test verifies rollback after a prior valid write. |
| Report formatting | Two Markdown drafts with six sections and first-page team placeholders | Draft structure present. Actual team evidence and printed 125% layout are pending. |
| Data engineering | SQLite statistics, ORM batching, transaction and isolation notes, optional PostgreSQL configuration | SQLite and PostgreSQL 17.12 verified. Concurrent writers and executed plans passed. Compose configuration validated; Docker Engine execution remains pending. |
| Quality and delivery | Django tests, Playwright scenarios, CI, separate image workflow, demo fixtures and guide | Local PostgreSQL and SQLite suites passed. Edge passed against PostgreSQL over HTTP. Ruff and dependency checks passed. Hosted CI and deployment remain pending. |



