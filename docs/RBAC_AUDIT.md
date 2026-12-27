# RBAC baseline audit

| Requirement | Current implementation | Status | Required changes | Acceptance criteria | Test coverage |
|---|---|---|---|---|---|
| Unified login and four roles | Django authentication and four stored roles | Partial | Distinct workspace routing; strict admin gate | Identity determines the workspace | Role/login tests |
| Student privacy | Student profile and published reports; gaps in dedicated pages | Partial | Scoped course, grade and learning outcome views | Only own published evidence | Student read/write tests |
| Instructor scoping | Assignment-filtered offering queryset | Partial | Separate teaching writes from oversight reads | Assignment required; contribution changes denied | Assignment and grade tests |
| Head read-only grades | Shared offering helper also authorizes writes | Incorrect | Separate read and write policies; dedicated grade viewer | Head cannot write, import or publish through any endpoint or grade service | Direct endpoint and service regression tests |
| Course contribution matrix | Offering-level weights consumed by Decimal scoring | Partial | Scoped transactional editor, history and export | 1–5; blank clears; raw grades unchanged | Matrix and scoring tests |
| System administration | Django admin; instructor assignment exposed to heads | Incorrect | Custom operational pages, assignment and user safeguards | Head cannot change assignments; last administrator preserved | Admin and revocation tests |
| Audit history | Offering-scoped events, usually counts | Partial | System timeline and before/after changes | Actor, timestamp and scope visible to administrators | Audit assertions |
| Assessment and archive metadata | Max score and publication; history through protected FKs | Partial | Incremental metadata and non-destructive archive flags | Prior associations remain intact | Migration and score regression |
| Demo accounts and verification | Existing seeded synthetic users and published reference grades | Partial | Opt-in development aliases and role rehearsal | Preserve existing credentials; reference remains 90/80 | Seed and smoke tests |

Inspected models, Django auth, URL configuration, forms/views, templates, role policies, grades, imports, reports, scoring, seed data and existing tests before applying the changes.
