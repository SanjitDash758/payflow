/**
 * Responses the FastAPI backend actually returns (repo commit f0ded04).
 * These four routes are the whole API: there are no list or detail endpoints.
 */

/** POST /payments (202). Body: customer_id, amount, currency. Header: Idempotency-Key.
 *  Errors: 404 unknown customer, 409 key reused with a different request. */
export interface PaymentRead {
  id: number
  customer_id: number
  /** Pydantic serialises Decimal as a string. */
  amount: string
  currency: string
  status: import('./domain').PaymentStatus
  idempotency_key: string
}

/** POST /payments/{payment_id}/process. Errors: 404, 409. Unauthenticated today. */
export interface ProcessPaymentResult {
  payment_id: number
  status: import('./domain').PaymentStatus
  message: string
}

/** GET / */
export interface RootResponse { message: string; status: string }

/** GET /health/database */
export interface DatabaseHealth { database: string; status: string }
