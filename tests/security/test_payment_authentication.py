"""The test will:
- Send a request without authentication.
- Mock the payment workflow to prevent actual payment processing.
- Verify whether the route allows the request to reach the workflow.
- Avoid starting the maintenance worker or connecting to PostgreSQL. 
"""

from fastapi.testclient import TestClient
from app.main import app
from app.core.database import get_db
from app.workflows.payment_workflow import PaymentWorkflow


def test_unauthenticated_user_can_trigger_payment_processing(
    monkeypatch,
):
    workflow_calls = []

    def fake_execute(self, payment_id):
        workflow_calls.append(payment_id)
        return {
            "payment_id": payment_id,
            "status": "PROCESSING",
        }

    monkeypatch.setattr(
        PaymentWorkflow,
        "execute",
        fake_execute,
    )

    def override_get_db():
        yield object()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    try:
        client = TestClient(app)

        response = client.post(
            "/payments/123/process"
        )

    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

    assert response.status_code == 200
    assert workflow_calls == [123]
