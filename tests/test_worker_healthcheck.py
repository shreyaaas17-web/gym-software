from unittest.mock import patch

import pytest

from app.workers.healthcheck import main


def test_worker_healthcheck_runs_a_database_probe():
    with patch("app.workers.healthcheck.engine") as engine:
        main()

    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.assert_called_once()
    assert str(connection.execute.call_args.args[0]) == "SELECT 1"


def test_worker_healthcheck_propagates_database_failures():
    with patch("app.workers.healthcheck.engine") as engine:
        connection = engine.connect.return_value.__enter__.return_value
        connection.execute.side_effect = RuntimeError("database unavailable")

        with pytest.raises(RuntimeError, match="database unavailable"):
            main()
