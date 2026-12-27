# Report measurements

`python manage.py measure_reports` on PostgreSQL 16, single development machine, generated data that is rolled back afterwards: 1,000 students, 20 courses, 50,000 grades.

| Way of answering the course × outcome report | Time |
|---|---:|
| Scoring service in Python, live | 1,467 ms |
| Materialized view with `GROUP BY CUBE` (median of 9) | 119 ms |
| `REFRESH MATERIALIZED VIEW CONCURRENTLY`, 60,610 rows | 876 ms |

Both ways returned the same means, counts and below-threshold counts. Repeat the measurement on your own machine before quoting it.
