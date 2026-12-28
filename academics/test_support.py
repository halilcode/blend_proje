from secrets import token_urlsafe
from unittest.mock import patch

from django.core.management import call_command

DEMO_TEST_PASSWORD = token_urlsafe(24)


def seed_test_demo(**kwargs):
    with patch.dict("os.environ", {"OUTCOMIA_DEMO_PASSWORD": DEMO_TEST_PASSWORD}):
        call_command("seed_demo", **kwargs)
