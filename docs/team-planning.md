# Team planning

## Proposed responsibility split

| Owner | Responsibility | Reviewer |
|---|---|---|
| Member A | Schema, migrations, scoring service and database evidence | Member B |
| Member B | Authentication, authorization, gradebook and imports | Member C |
| Member C | Interaction, accessibility, student profile and analytics | Member D |
| Member D | Automated tests, releases, reports and live demonstration | Member A |

Replace slots with actual names and link verified work items or pull requests. Use a GitHub Projects board with Backlog, Ready, In Progress, Review and Done.

## Product backlog

| Item | Acceptance | Suggested points |
|---|---|---:|
| Role and scope | Four roles can sign in; students and unassigned instructors are denied course management | 5 |
| PO calculation | Exact weighted reference and coverage pass tests | 8 |
| Grade workflow | Assigned instructor edits, validates and publishes grades; conflicts are detected | 8 |
| Student profile | Eleven outcomes, drill-down, simulation and authorized download | 8 |
| Grade import | CSV/XLSX preview rejects invalid rows; successful commit is atomic | 5 |
| Department insights | Actual scores, sample sizes and curriculum gaps honor filters | 8 |
| Syllabus review | Supported PDF extracts for editable review and records an independent version | 5 |
| Demonstration | Seed, reports, CI evidence and demo steps reproduce independently | 5 |

## Sprint template

Record dates, goal, available capacity, selected issues and estimated points at planning. At review, list accepted issues with links and total their estimated points. Velocity is the total accepted points per completed sprint. Record carryover and one concrete retrospective action. Suggested cycle is one week. Actual duration, completed sprints and velocity remain for the team to document.
