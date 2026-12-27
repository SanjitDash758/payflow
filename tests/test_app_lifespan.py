import asyncio
import logging
import threading
import pytest
from fastapi.testclient import TestClient
import app.main as main


class ControlledMaintenanceWorker:
    instances = []

    def __init__(self):
        self.started = threading.Event()
        self.stop_requested = threading.Event()
        self.stopped = threading.Event()

        ControlledMaintenanceWorker.instances.append(self)

    def run_forever(self):
        self.started.set()
        self.stop_requested.wait()
        self.stopped.set()

    def stop(self):
        self.stop_requested.set()


@pytest.fixture(autouse=True)
def reset_worker_instances(monkeypatch):
    ControlledMaintenanceWorker.instances.clear()

    monkeypatch.setattr(
        main,
        "OutboxMaintenanceWorker",
        ControlledMaintenanceWorker,
    )


def test_fastapi_lifespan_starts_and_stops_maintenance_worker():
    with TestClient(main.app) as client:
        assert len(ControlledMaintenanceWorker.instances) == 1

        worker = ControlledMaintenanceWorker.instances[0]
        thread = main.app.state.outbox_maintenance_thread

        assert worker.started.wait(timeout=2)
        assert thread.is_alive()

        response = client.get("/")

        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    assert worker.stop_requested.is_set()
    assert worker.stopped.is_set()
    assert not thread.is_alive()


def test_fastapi_lifespan_prevents_duplicate_active_worker():
    async def exercise_lifespan():
        async with main.lifespan(main.app):
            assert len(ControlledMaintenanceWorker.instances) == 1

            worker = ControlledMaintenanceWorker.instances[0]
            assert worker.started.wait(timeout=2)

            with pytest.raises(
                RuntimeError,
                match="already running",
            ):
                async with main.lifespan(main.app):
                    pass

            assert len(ControlledMaintenanceWorker.instances) == 1

    asyncio.run(exercise_lifespan())

    worker = ControlledMaintenanceWorker.instances[0]
    assert worker.stop_requested.is_set()
    assert worker.stopped.is_set()


def test_fastapi_lifespan_logs_publisher_disabled(caplog):
    with caplog.at_level(logging.INFO, logger="app.main"):
        with TestClient(main.app):
            pass

    assert (
        "Outbox publisher worker disabled: "
        "no production publisher configured."
    ) in caplog.text
