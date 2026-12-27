# Academic Observatory

Sign in as the seeded student and open Observatory. The timeline starts on the most recent enrolled term, or the term selected in the student dashboard. A missing score stays unavailable. Percentage values come from the existing scoring service. The recap's course count describes courses with every configured assessment published and graded. It does not confer course completion or credit.

- Drag the globe or DNA with mouse or touch. Choose a point or a keyboard-accessible outcome button to inspect contributing courses and assessments.
- Use Time Machine to select terms, play or pause the journey, and compare with the immediately preceding term. Changes appear only where both terms have scores.
- Use Ctrl+K or Cmd+K for available features, scoped courses and theme selection.
- Export the active visualization or the recap's summary to PNG. The summary excludes student name and number.
- The glass-book login uses the existing artwork and a once-per-session visual entrance after successful login.
- Three.js is bundled locally with its MIT license. WebGL failure switches to a 2D chart while retaining the same evidence and controls. Rendering is paused offscreen, when the tab is hidden, or when a modal covers the main model.

## Run and verify

Use the existing setup in the root README. Start Django with `python manage.py runserver` after installing dependencies and migrating. Run `python manage.py seed_demo` for local demo accounts.

For the browser check, install the Playwright browser or set `OUTCOMIA_BROWSER_CHANNEL=msedge`. Run `python e2e/observatory_check.py` with the seeded server running. Set `OUTCOMIA_URL` to override its default of `http://127.0.0.1:8000`. Set `OUTCOMIA_CAPTURE` to choose where screenshots go.

The browser check verifies real WebGL, the no-WebGL fallback, semester selection and playback, the outcome inspector, DNA switch, PNG downloads, recap navigation, the card, all four themes, role-scoped commands and horizontal fit at four viewport sizes. The course count and all score data are computed from published assessment records and enrollment data.

## Preview

- [Globe at 1920 × 1080](observatory-preview/globe-1920.png)
- [Globe at 1440 × 900](observatory-preview/globe-1440.png)
- [Globe at 1366 × 768](observatory-preview/globe-1366.png)
- [Globe at 390 × 844](observatory-preview/globe-390.png)
- [Academic DNA](observatory-preview/dna-1440.png)
- [Academic Wrapped](observatory-preview/wrapped-1440.png)

Local verification passed 23 PostgreSQL tests, the four existing Edge browser scenarios, and the Observatory browser check with software WebGL and a separate WebGL-disabled browser session. Ruff and the migration consistency check passed. The browser run validates rendering and interactions. It does not establish a 60 FPS benchmark on a presentation laptop.
