"""Keep Design regressions independent of the operator's local installation."""
import pytest


def pytest_configure(config):
    # The WSGI application is created during module import, before fixtures run.
    # Provider and storage tests supply their own settings and temporary databases.
    env = pytest.MonkeyPatch()
    for name in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "ECE329_GENERATOR", "ECE329_DATABASE_PATH"):
        env.delenv(name, raising=False)
    config.add_cleanup(env.undo)
