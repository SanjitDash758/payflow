from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class PaymentCreate(BaseModel):
    customer_id: int = Field(gt=0)
    amount: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2
    )
    currency: str = Field(min_length=3, max_length=3)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
# from_attributes=True lets Pydantic build the response from a SQLAlchemy object.
    id: int
    customer_id: int
    amount: Decimal
    currency: str
    status: str
    idempotency_key: str
