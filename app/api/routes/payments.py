from typing import Annotated
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.schemas.payment import PaymentCreate, PaymentRead
from app.services.payment_execution_service import PaymentNotFoundError
from app.services.payment_service import PaymentService
from app.services.payment_state_service import InvalidPaymentTransitionError
from app.workflows.payment_workflow import PaymentWorkflow
from app.workflows.payment_intake_workflow import PaymentIntakeWorkflow

router = APIRouter(
    prefix="/payments",
    tags=["payments"]
)


@router.post(
    "",
    response_model=PaymentRead,
    status_code=202
)
def create_payment(
    payload: PaymentCreate,
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=100
        )
    ],
    db: Session = Depends(get_db),
):
    workflow = PaymentIntakeWorkflow(db)

    return workflow.execute(
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/{payment_id}/process",
    status_code=200
)
def process_payment(
    payment_id: int,
    db: Session = Depends(get_db),
):
    workflow = PaymentWorkflow(db)

    try:
        return workflow.execute(payment_id)

    except PaymentNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except InvalidPaymentTransitionError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc)
        )
    

