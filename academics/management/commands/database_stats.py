from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Print row and column counts and available per-table storage measurements."

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                cursor.execute("SHOW transaction_isolation")
                self.stdout.write(f"PostgreSQL isolation: {cursor.fetchone()[0]}")
            else:
                self.stdout.write(f"Database: {connection.vendor}. Unavailable measurements are shown as n/a.")
            self.stdout.write("table\trows\tcolumns\traw_bytes\tindex_bytes\ttotal_bytes")
            for table in sorted(connection.introspection.table_names(cursor)):
                cols = len(connection.introspection.get_table_description(cursor, table))
                cursor.execute(f"SELECT COUNT(*) FROM {connection.ops.quote_name(table)}")
                count = cursor.fetchone()[0]
                sizes = ("n/a", "n/a", "n/a")
                if connection.vendor == "postgresql":
                    cursor.execute(
                        "SELECT pg_relation_size(%s::regclass), pg_indexes_size(%s::regclass), "
                        "pg_total_relation_size(%s::regclass)", [table, table, table],
                    )
                    sizes = cursor.fetchone()
                elif connection.vendor == "sqlite":
                    try:
                        cursor.execute(
                            "SELECT SUM(CASE WHEN name = %s THEN pgsize ELSE 0 END), "
                            "SUM(CASE WHEN name <> %s THEN pgsize ELSE 0 END), SUM(pgsize) "
                            "FROM dbstat WHERE name = %s OR name IN "
                            "(SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=%s)",
                            [table, table, table, table],
                        )
                        result = cursor.fetchone()
                        if result[2] is not None:
                            sizes = result
                    except Exception:
                        pass
                self.stdout.write("\t".join(map(str, (table, count, cols, *sizes))))
