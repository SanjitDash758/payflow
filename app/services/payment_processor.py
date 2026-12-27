from decimal import Decimal
from app.models.payment import Payment


class PaymentProcessor:

    @staticmethod
    def process(payment: Payment) -> tuple[bool, str | None]:
        """
        Simulates a payment-processing decision.

        Returns:
            (success, error_message)
        """

        if payment.amount <= Decimal("10000.00"):
            return True, None

        return False, "Simulated processor: amount exceeds limit."
