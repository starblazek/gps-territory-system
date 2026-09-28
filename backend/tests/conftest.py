import os
import sys

def pytest_configure(config):
    if not os.environ.get("TEST_DATABASE_URL"):
        sys.exit("\nERROR: TEST_DATABASE_URL must be set for tests. "
                 "Do not run tests against the production/development database.\n")
