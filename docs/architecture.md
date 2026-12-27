# Architecture and data systems

## Runtime

```mermaid
flowchart LR
    Browser -->|Session cookie and CSRF| Django
    Django --> Scope[Role and offering policies]
    Scope --> Domain[Academics and scoring services]
    Domain --> DB[(PostgreSQL or SQLite)]
    Domain --> Files[OpenPyXL, pypdf, ReportLab]
    Domain -.->|optional| Cache[(Redis)]
    DB --> View[Materialized view: outcome scores]
```

The server-rendered modular monolith shares the Django session and ORM. Scoring, policies, grade mutation, import/export, insights and views have separate modules within the academics app. Assets and rendering work offline. Redis is an optional shared cache for department analytics; without it, or when it is down, the pages read the database.

## ER diagram

```mermaid
erDiagram
    DEPARTMENT ||--o{ USER : includes
    DEPARTMENT ||--o{ COURSE : owns
    DEPARTMENT ||--o{ PROGRAM_OUTCOME : defines
    COURSE ||--o{ OFFERING : schedules
    TERM ||--o{ OFFERING : contains
    USER ||--o{ TEACHING_ASSIGNMENT : teaches
    OFFERING ||--o{ TEACHING_ASSIGNMENT : assigns
    USER ||--o{ ENROLLMENT : registers
    OFFERING ||--o{ ENROLLMENT : contains
    OFFERING ||--o{ ASSESSMENT : evaluates
    OFFERING ||--o{ LEARNING_OUTCOME : defines
    OFFERING ||--o{ SYLLABUS_VERSION : archives
    OFFERING ||--o{ IMPORT_BATCH : receives
    OFFERING ||--o{ AUDIT_LOG : records
    ENROLLMENT ||--o{ GRADE : earns
    ASSESSMENT ||--o{ GRADE : evaluates
    ASSESSMENT ||--o{ ASSESSMENT_WEIGHT : supplies
    LEARNING_OUTCOME ||--o{ ASSESSMENT_WEIGHT : receives
    LEARNING_OUTCOME ||--o{ OUTCOME_WEIGHT : supplies
    PROGRAM_OUTCOME ||--o{ OUTCOME_WEIGHT : receives
    OFFERING ||--o{ COURSE_WEIGHT : supplies
    PROGRAM_OUTCOME ||--o{ COURSE_WEIGHT : receives
```

## Class and object relationships

```mermaid
classDiagram
    class Evidence {
        label
        value
        weight
        source Score
    }
    class Score {
        value
        numerator
        denominator
        possible
        coverage
    }
    class Enrollment
    class Grade
    class Assessment
    class Offering
    Score "1" *-- "0..*" Evidence
    Evidence "0..*" --> "0..1" Score : nested
    Offering "1" --> "0..*" Assessment
    Offering "1" --> "0..*" Enrollment
    Enrollment "1" --> "0..*" Grade
    Assessment "1" --> "0..*" Grade
```

Object instance: D0001 enrolls in Fall 2026 CSE 311 section 01. Its Midterm grade is 90 of 100 and Project grade is 80 of 100. LO2 receives weights 0.40 and 1.00. The remaining relationships are shown in the Brief and Guidelines assignment diagrams.

## Calculation

```mermaid
flowchart TD
    A[Published assessment grades] --> B[Normalize points to 0–100]
    B --> C[Weighted learning outcomes]
    C --> D[Weighted course program outcomes]
    D --> E[Course contribution weights 1–5]
    E --> F[Individual overall program outcomes]
    F --> G[Round for display]
```

Incoming weights need not sum to one. Divide weighted observed scores by observed weights. Missing or draft evidence is excluded from the numerator and observed denominator. An actual zero is included. Coverage propagates through the same weights, and partial measurements are provisional. A score with no evidence is unavailable. Retakes select the latest offering within the requested reporting scope by default. Set RETAKE_POLICY=all to count all qualifying attempts. Missing course contribution mappings leave the affected course outcome out of the overall profile.

## Grade import

```mermaid
flowchart LR
    A[Upload and match columns] --> B[Validate every row]
    B -->|Errors| C[Row messages]
    B -->|Valid| D[Session preview]
    D --> E[Confirm and lock assessment]
    E --> F[Validate revisions and write grades]
    F -->|Any failure| G[Rollback]
    F -->|Success| H[Commit grades, audit and history]
```

## Normalization

Department and term names have independent determinants. Department plus course code determines course title. Course, term and section determine an offering. Offering and student determine enrollment. Enrollment and assessment determine points and revision. Mapping weights depend on the two referenced records. These entities and unique constraints avoid derivative grade and score storage. An offering owns assessment and LO configuration, so new terms and saved syllabus versions do not overwrite prior offering evidence. Administrators can still intentionally correct an earlier offering.

The pilot's department is its PO catalog boundary. An independent program entity, repeatable assessment type catalog and finer student/instructor profile entities would be appropriate when a department hosts multiple separately governed programs. Raw syllabus extraction snapshots use JSON for labeled variable-length metadata and preserve explicit mappings for inspection.

B-tree indexes generally come from PostgreSQL foreign keys via Django indexes and from uniqueness rules. The audit log has an offering/time composite index. Reports batch load scoring relations and count one student profile per PO. A star schema could use a grade fact with student, term, course and assessment dimensions. A snowflake could split department from course dimensions. Both become candidates when measured reporting volume justifies a separate analytical store.

## Operations

PostgreSQL runs with the driver and server defaults unless the deployment overrides them. The stats command reports actual isolation. PostgreSQL row locks serialize writes to the same assessment. Grade revisions identify conflicting edits. SQLite uses its writer locking and supplies a convenient local demo; simultaneous write contention can produce a retryable database error.

Use PostgreSQL `pg_dump --format=custom` for consistent logical backups and test `pg_restore` into a separate database. Back up production secrets separately and establish retention and restore targets with the department. All other reports are computed from current data. Database outages cause request failures. The grade transaction prevents partial batches when database writes fail.

The course × outcome report reads a materialized view, `academics_outcome_score`: one row per enrollment and program outcome, with student, course, offering and term keys, so it is the fact table of a small star schema. The report asks for `GROUP BY CUBE (offering, outcome)`, which returns cells, row totals, column totals and the grand total in one query. `REFRESH ... CONCURRENTLY` keeps readers working on the old rows, and the page shows the age of the data and how many changes are newer. `measure_reports` compares it with the scoring service; see [measurements](measurements.md).

Partitions and replicas were not provisioned. Collect PostgreSQL plans with `EXPLAIN (ANALYZE, BUFFERS)` on enrollment by offering and published grades by assessment before introducing them. Consider read replicas for sustained read contention, date partitions for evidence retention at large scale, and a precomputed analytical store once repeated aggregation misses an agreed latency target.
