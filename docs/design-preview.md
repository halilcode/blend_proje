# Outcomia interface preview

The preview uses the seeded academic data. The supplied glass-book artwork and the three fonts are served locally. The fonts include their Open Font License files under `static/fonts`.

| Screen | Preview |
|---|---|
| Sign in | [Desktop](design-preview/01-login.png) · [Mobile](design-preview/08-mobile-login.png) |
| Competency profile | [Dark](design-preview/02-student.png) · [Light](design-preview/10-light-theme.png) · [Mobile](design-preview/09-mobile.png) |
| Outcome explorer | [Evidence flow](design-preview/03-outcome.png) |
| Grade simulator | [Actual and hypothetical scores](design-preview/04-simulator.png) |
| Instructor workspace | [Course offerings](design-preview/05-instructor.png) · [Gradebook](design-preview/06-gradebook.png) |
| Department workspace | [Outcome analytics](design-preview/07-department.png) |

The visual review used an initial capture, a refinement capture, and the final capture. The final Playwright pass checked login, student, gradebook and department layouts at 1920 × 1080, 1440 × 900, 1366 × 768, 1024 × 768, 768 × 1024 and 390 × 844. It also exercised password visibility, keyboard selection in the outcome flow, the mobile drawer, the simulator calculation and reset, the theme switch and heatmap filtering.

The login uses the existing Django username. Simulation submits the existing calculation form. The outcome flow and its expandable tables use the same score and weight evidence.

Final regression results: 20 PostgreSQL tests and 4 real-HTTP Edge Playwright tests passed. Ruff passed and Django found no migration changes. The department workspace shortcut label was differentiated from the sidebar link before the final browser regression run.
