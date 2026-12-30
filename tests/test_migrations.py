import os
import subprocess
import sys


def test_migrations_match_models(tmp_path):
    # A subprocess, as `alembic` runs for real: other tests add test-only tables to Base.metadata in this process.
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'm.db').as_posix()}"}

    def alembic(*args):
        return subprocess.run([sys.executable, "-m", "alembic", *args], env=env, capture_output=True, text=True)

    for args in (["upgrade", "head"], ["check"], ["downgrade", "base"]):  # check: a model changed, no migration
        result = alembic(*args)
        assert result.returncode == 0, result.stderr
