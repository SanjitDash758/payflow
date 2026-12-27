from app.core.payment_states import (
    PaymentStatus,
    ALLOWED_TRANSITIONS,
)


class InvalidPaymentTransitionError(Exception):
    pass


class PaymentStateService:

    @staticmethod
    def transition(
        current_status: str,
        new_status: PaymentStatus,
    ) -> PaymentStatus:

        current = PaymentStatus(current_status)

        allowed = ALLOWED_TRANSITIONS[current]

        if new_status not in allowed:
            raise InvalidPaymentTransitionError(
                f"Transition from {current.value} "
                f"to {new_status.value} is not allowed."
            )

        return new_status
