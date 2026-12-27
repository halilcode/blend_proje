# Outcomia

Outcomia is a Django workspace for tracking learning and program outcomes in the CSE 311 and CSE 321 team-project context. It connects assessment grades to learning outcomes, course contributions and program outcomes. Students can inspect the evidence behind results, simulate grades and explore Academic Observatory. Instructors manage assigned courses and assessments. Department heads review their curriculum and accreditation evidence. Administrators manage accounts, assignments, imports, and activity policy.

## Features

- Four role-based workspaces, personalized greetings, and a session-scoped activity drawer.
- Academic Globe, Academic DNA, Time Machine, Academic Wrapped, and grade simulation.
- Version-aware gradebook, CSV and XLSX imports (including Turkish Excel files), outcome mappings and contributions.
- Course setup from a syllabus PDF in English or Turkish: learning outcomes, assessments and suggested weights.
- Course × outcome results from a PostgreSQL materialized view, with visible data age.
- Course participants, privacy-aware presence and department engagement reporting.
- PDF reports, audit history, read-only versioned JSON API and optional grade notifications.
- Local fonts, artwork and Three.js modules with responsive light and dark themes.

## Architecture

Python 3.12+ and Django 6 serve the HTML templates and local JavaScript. PostgreSQL backs production and SQLite is available for local development. Django authentication and course policies scope every role's records. Enrollment links students to term-specific offerings. Assessments and grades feed weighted learning and program outcomes. Audit events, dashboard visits, notification read markers and course activity use separate models. Gunicorn serves the WSGI app and WhiteNoise serves the collected static assets.

## Setup

```bash
pip install -r requirements.txt
```

```bash
python manage.py migrate
```

```bash
python manage.py seed_role_demo
```

```bash
python manage.py runserver
```

Local demo accounts (password `outcomia-demo-2026`): students `elif`, `can`, `deniz`, `mert`; instructors `hoca`, `hoca2`; department head `bolum_baskani`; administrator `admin`. Details, PostgreSQL and the setup scripts are in [KURULUM.md](KURULUM.md).

## Testing and deployment

Install `requirements-dev.txt` and run `python manage.py test` or `python -m pytest`. The PostgreSQL suite also covers concurrent grade updates. Browser tests in `e2e/` need a running seeded application, a supported Playwright browser, `OUTCOMIA_URL` and the corresponding local `OUTCOMIA_DEMO_PASSWORD`. Run `python -m pytest e2e/browser.py e2e/workspace.py e2e/participants.py` to exercise the browser flows.

[DEPLOYMENT.md](DEPLOYMENT.md) covers GitHub and Render, including the supplied [Blueprint](render.yaml), production environment variables, migrations and health check. See the [transfer checklist](TRANSFER-CHECKLIST.md) for the handoff steps.

## Development process

- **Backlog:** GitHub Issues as user stories with acceptance criteria, on the *Blend Sprint Board* (Backlog, To Do, Doing, Done). Each sprint is a milestone.
- **Estimates:** Planning Poker with 1, 3, 5, 8 and 13. A 13-point story is split before it enters a sprint.
- **Branches:** `main` is the deployed version, `develop` collects finished work, and every story gets its own `feature/…` or `docs/…` branch from `develop`. `release/1.0` takes bug fixes only.
- **Pull requests:** `main` and `develop` are protected. A pull request needs green CI and one approval, and is merged with a merge commit so that every author stays visible.
- **Done** means: acceptance criteria met, tests written, CI green, pull request approved and merged.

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

