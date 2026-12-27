# Outcomia

Outcomia is a Django workspace for tracking learning and program outcomes in the CSE 311 and CSE 321 team-project context. It connects assessment grades to learning outcomes, course contributions and program outcomes. Students can inspect the evidence behind results, simulate grades and explore Academic Observatory. Instructors manage assigned courses and assessments. Department heads review their curriculum and accreditation evidence. Administrators manage accounts, assignments, imports, and activity policy.

## Features

- Four role-based workspaces, personalized greetings, and a session-scoped activity drawer.
- Academic Globe, Academic DNA, Time Machine, Academic Wrapped, and grade simulation.
- Version-aware gradebook, CSV and XLSX imports, syllabus review, outcome mappings and contributions.
- Course participants, privacy-aware presence and department engagement reporting.
- PDF reports, audit history, read-only versioned JSON API and optional grade notifications.
- Local fonts, artwork and Three.js modules with responsive light and dark themes.

## Architecture

Python 3.14 and Django 6 serve the HTML templates and local JavaScript. PostgreSQL backs production and SQLite is available for local development. Django authentication and course policies scope every role's records. Enrollment links students to term-specific offerings. Assessments and grades feed weighted learning and program outcomes. Audit events, dashboard visits, notification read markers and course activity use separate models. Gunicorn serves the WSGI app and WhiteNoise serves the collected static assets.

## Setup

Run `setup.ps1 -Mode fresh` on Windows or `sh setup.sh --mode fresh` on macOS/Linux. Add the optional demo flag and provide a new local synthetic password to seed a demonstration database. Start with `start.ps1` or `sh start.sh`. Instructions are in [KURULUM.md](KURULUM.md). For a private restoration, use the restore setup mode and [RESTORE.md](RESTORE.md).

## Testing and deployment

Install `requirements-dev.txt` and run `python manage.py test` or `python -m pytest`. The PostgreSQL suite also covers concurrent grade updates. Browser tests in `e2e/` need a running seeded application, a supported Playwright browser, `OUTCOMIA_URL` and the corresponding local `OUTCOMIA_DEMO_PASSWORD`. Run `python -m pytest e2e/browser.py e2e/workspace.py e2e/participants.py` to exercise the browser flows.

[DEPLOYMENT.md](DEPLOYMENT.md) covers GitHub and Render, including the supplied [Blueprint](render.yaml), production environment variables, migrations and health check. See the [transfer checklist](TRANSFER-CHECKLIST.md) for the handoff steps.

## Project layout

| Path | Purpose |
|---|---|
| `academics/` | Domain models, scoring, authorization, views, API, management commands, and tests |
| `config/` | Django configuration and URL routing |
| `templates/` | Server-rendered interface |
| `static/` | Original assets, styles, fonts and JavaScript |
| `locale/` | Translation catalogs |
| `docs/` | Architecture, academic requirements, and feature notes |
| `e2e/` · `samples/` | Browser checks and synthetic import fixtures |

