from django.core.management.base import BaseCommand

from academics.outcome_results import refresh_scores


class Command(BaseCommand):
    help = "Refresh the stored course × program outcome scores (PostgreSQL materialized view)."

    def handle(self, *args, **options):
        done = refresh_scores()
        if options["verbosity"]:
            self.stdout.write(f"{done.rows} scores refreshed in {done.milliseconds} ms.")
