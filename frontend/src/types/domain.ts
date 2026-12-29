/**
 * Database record shapes from app/models (repo commit f0ded04).
 * No endpoint exposes these yet, so pages that use them can only show demo data.
 */
export type PaymentStatus = 'PENDING' | 'PROCESSING' | 'SUCCEEDED' | 'FAILED'
export type JobStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED'
export type OutboxStatus = 'PENDING' | 'PROCESSING' | 'PUBLISHED' | 'FAILED'

export interface PaymentRecord {
  id: number
  customer_id: number
  amount: string
  currency: string
  status: PaymentStatus
  idempotency_key: string
  created_at: string
}

export interface TransactionRecord {
  id: number
  payment_id: number
  attempt_number: number
  result: Extract<PaymentStatus, 'SUCCEEDED' | 'FAILED'>
  error_message: string | null
  created_at: string
}

export interface JobRecord {
  id: number
  job_type: string
  payload: Record<string, unknown>
  status: JobStatus
  attempts: number
  max_attempts: number
  locked_by: string | null
  lease_expires_at: string | null
  fencing_token: number
  available_at: string
  last_error: string | null
}

export interface OutboxEventRecord {
  id: number
  event_id: string
  event_type: string
  aggregate_id: number
  status: OutboxStatus
  attempts: number
  max_attempts: number
  locked_by: string | null
  fencing_token: number
  created_at: string
  published_at: string | null
}

/** The table stores no event type or result; a row only means "handled". */
export interface ProcessedEventRecord {
  id: number
  consumer_name: string
  event_id: string
  processed_at: string
}
