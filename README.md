# PayFlow — Fault-Tolerant Payment Processing & Recovery Engine

**A reliability-focused backend engineering project exploring payment processing, distributed job execution, and failure recovery.**

Built with **Python, FastAPI, PostgreSQL, and SQLAlchemy**, PayFlow explores how backend systems maintain consistency and recover from failures involving concurrent workers, expired leases, duplicate events, and interrupted processing.

Rather than focusing only on API development, this project investigates deeper backend engineering challenges: transaction boundaries, concurrency control, worker ownership, event delivery guarantees, and reliable failure recovery.

> **Project focus:** Backend Engineering · Reliability Engineering · Distributed Systems · System Architecture

---

## Table of Contents

- [Overview](#overview)
- [Core Features](#core-features)
- [Architecture](#architecture)
- [Engineering Concepts](#engineering-concepts)
- [Technology Stack](#technology-stack)
- [Reliability and Failure Handling](#reliability-and-failure-handling)
- [Testing](#testing)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Database Configuration](#database-configuration)
- [Database Migrations](#database-migrations)
- [Running the Application](#running-the-application)
- [Engineering Decisions](#engineering-decisions)
- [Current Limitations](#current-limitations)
- [Roadmap](#roadmap)

---

## Overview

Payment processing systems must handle much more than successful requests.

They must remain consistent when clients retry requests, workers crash, multiple processes compete for resources, database operations fail, or events are delivered more than once.

PayFlow explores these challenges through a modular backend architecture.

The primary engineering objectives are:

- Maintain consistency across payment operations.
- Prevent duplicate payment creation through idempotency.
- Coordinate concurrent background workers safely.
- Recover eligible jobs after worker failures.
- Prevent stale workers from modifying database state using outdated ownership.
- Persist business events reliably using the Transactional Outbox Pattern.
- Handle duplicate event delivery through idempotent consumption.
- Validate system behavior through integration and concurrency testing.

## Core Features

| Feature                 | Description                                                              |
| ----------------------- | ------------------------------------------------------------------------ |
| Payment workflow        | Coordinates payment execution and related business operations.           |
| Idempotency             | Prevents duplicate payment creation for repeated requests.               |
| Transaction management  | Coordinates related database changes atomically.                         |
| Background jobs         | Supports asynchronous job processing.                                    |
| Concurrent job claiming | Uses PostgreSQL row-level locking and `SKIP LOCKED`.                     |
| Lease-based ownership   | Gives workers temporary ownership of jobs.                               |
| Fencing tokens          | Protects database state transitions against stale ownership generations. |
| Job recovery            | Recovers eligible jobs after lease expiration.                           |
| Transactional Outbox    | Persists events alongside business-state changes.                        |
| Idempotent consumers    | Prevents duplicate event processing.                                     |
| Outbox maintenance      | Finalizes expired events that have exhausted their attempts.             |
| Application lifecycle   | Manages the maintenance worker through FastAPI lifespan.                 |

## Architecture

PayFlow separates API handling, workflow orchestration, business services, repositories, background workers, and event consumers.

### High-level architecture

```mermaid
flowchart TD
    A[Client] --> B[FastAPI]
    B --> C[Payment API]
    C --> D[Payment Workflow]
    D --> E[Payment Execution Service]
    E --> F[(PostgreSQL)]
    D --> G[Outbox Repository]
    G --> F

    F --> H[Outbox Events]

    H -. Future integration .-> I[Production Publisher]
    I -. Future integration .-> J[External Message Broker]
    J -. Future integration .-> K[Event Consumer]
    K --> L[Consumer Deduplication]
    L --> F

    M[Outbox Maintenance Worker] --> F
```

**Implementation boundary:** Payment processing, Outbox persistence, consumer logic, and Outbox maintenance are implemented. The production publisher and external message broker integration are not yet implemented. The publisher is intentionally disabled in the current application.

The consumer implementation is available for integration testing, but the complete external broker-to-consumer delivery path remains future work.

### Background job lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> PROCESSING: Worker claims job
    PROCESSING --> COMPLETED: Successful execution
    PROCESSING --> FAILED: Permanent failure
    PROCESSING --> PENDING: Retry scheduled
    PROCESSING --> PROCESSING: Expired lease recovered
    PROCESSING --> FAILED: Attempts exhausted
```

### Worker ownership lifecycle

A worker receives temporary ownership when it claims a job.

Ownership is represented through:

- `locked_by`
- `locked_at`
- `lease_expires_at`
- `fencing_token`

When a lease expires, another worker can recover the job and receive a new fencing token.

Protected database updates validate the current ownership information and token. This prevents an outdated worker from successfully performing those protected state transitions.

Fencing-token protection applies to the database operations that validate the token. It does not automatically protect arbitrary external side effects unless the external system also participates in fencing or equivalent ownership validation.

## Engineering Concepts

### 1. Idempotency

Payment requests use idempotency keys.

- Same key + same payload: return the existing result.
- Same key + different payload: reject the request with an idempotency conflict.

This allows clients to retry requests without unintentionally creating duplicate payment records.

### 2. Transaction Boundaries

The payment workflow coordinates payment finalization and Outbox event creation within the relevant database transaction.

This ensures that the business-state change and its corresponding event record are committed together.

### 3. Concurrent Job Processing

PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` is used to coordinate job claiming.

Multiple workers can claim different eligible jobs without waiting for jobs already locked by other workers.

### 4. Lease-Based Ownership

Workers hold temporary ownership of jobs.

Expired leases make jobs eligible for recovery, while active leases protect jobs from premature reassignment.

### 5. Fencing Tokens

Fencing tokens provide an ownership generation number.

Every successful recovery advances the token. Protected database updates validate the current owner and token so stale workers cannot finalize jobs using outdated ownership information.

For external systems, equivalent protection requires the external resource to validate fencing information as well.

### 6. Transactional Outbox Pattern

Outbox records are persisted in the same database transaction as the associated business-state changes.

This avoids relying on two independent writes to a database and an external message broker.

A separate publisher is still required to deliver persisted events to an external broker. That integration is not currently implemented.

### 7. Idempotent Event Consumption

Consumers use stable event identifiers and deduplication records to prevent duplicate business effects.

The design assumes at-least-once delivery rather than relying on exactly-once message delivery.

### 8. Failure Recovery

The project includes recovery mechanisms for:

- Expired job leases.
- Exhausted job attempts.
- Expired Outbox event leases.
- Failed event publication attempts.
- Duplicate event delivery.
- Lost publisher acknowledgments.
- Concurrent maintenance operations.

---

## Technology Stack

| Technology        | Purpose                         |
| ----------------- | ------------------------------- |
| Python            | Backend implementation          |
| FastAPI           | API framework                   |
| PostgreSQL        | Relational database             |
| SQLAlchemy        | ORM and database operations     |
| Psycopg           | PostgreSQL driver               |
| Pydantic Settings | Environment-based configuration |
| Alembic           | Database schema migrations      |
| Pytest            | Automated testing               |
| HTTPX             | HTTP testing support            |
| Uvicorn           | ASGI application server         |

## Reliability and Failure Handling

Reliability is a central design consideration in PayFlow.

The project explores the following failure scenarios:

| Failure scenario                  | Engineering mechanism                         |
| --------------------------------- | --------------------------------------------- |
| Client retries a payment request  | Idempotency                                   |
| Multiple workers claim jobs       | Row-level locking and `SKIP LOCKED`           |
| Worker crashes during processing  | Lease expiration and recovery                 |
| Old worker resumes execution      | Fencing-token validation on protected updates |
| Database transaction fails        | Transaction rollback                          |
| Event is delivered more than once | Consumer deduplication                        |
| Publisher acknowledgment is lost  | Retry and idempotent consumption              |
| Outbox event exhausts attempts    | Maintenance finalization                      |
| Application shuts down            | Worker stop signal and thread joining         |

## Testing

PayFlow uses pytest to validate successful execution, concurrency behavior, and failure recovery.

Testing areas include:

- Payment idempotency.
- Payment and Outbox integration.
- Concurrent job processing.
- Expired job recovery.
- Lease ownership validation.
- Fencing-token protection.
- Duplicate event delivery.
- Consumer deduplication.
- Retry after acknowledgment loss.
- Outbox maintenance.
- Concurrent maintenance workers.
- Database rollback behavior.
- FastAPI application lifecycle.

### Last recorded test result

**December 27, 2026**

```text
36 passed, 1 warning in 8.19s
```

This is a historical test result, not a guarantee about the current repository state. Run the test suite again to verify subsequent changes.

### Run the complete test suite

```bash
python -m pytest -v
```

### Run a specific test module

```bash
python -m pytest tests/test_job_recovery.py -v
```

### Display print output

```bash
python -m pytest tests/test_job_recovery.py -v -s
```

### Test database safety

Integration tests require a dedicated PostgreSQL test database configured through `PAYFLOW_TEST_DATABASE_URL`.

**Important:** Some test fixtures delete existing records from database tables. Never configure the test database URL to point to production or a database containing data you need to preserve.

Run tests that share database tables serially to avoid interference.

## Project Structure

```text
payflow/
│
├── app/
│   ├── api/
│   │   └── routes/
│   ├── consumers/
│   ├── core/
│   ├── models/
│   ├── repositories/
│   ├── schemas/
│   ├── scripts/
│   ├── services/
│   ├── utils/
│   ├── workers/
│   ├── workflows/
│   └── main.py
│
├── migration/
│   └── versions/
│
├── tests/
│
├── .gitignore
├── alembic.ini
├── requirements.txt
└── README.md
```

## Getting Started

### Prerequisites

- Python (developed and tested locally with Python 3.14.0)
- PostgreSQL
- Git

### 1. Clone the repository

```bash
git clone https://github.com/SanjitDash758/payflow.git
cd payflow
```

### 2. Create a virtual environment

**Windows:**

```powershell
python -m venv venv
venv\Scripts\activate
```

**Linux/macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

```env
DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/payflow
```

Replace the credentials and database name with your local PostgreSQL configuration.

### 5. Apply database migrations

```bash
alembic upgrade head
```

### 6. Start the application

```bash
uvicorn app.main:app --reload
```

The application will be available at:

- API: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- ReDoc: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

## Database Configuration

PayFlow uses Pydantic Settings to load the application database URL.

| Variable                    | Purpose                                       |
| --------------------------- | --------------------------------------------- |
| `DATABASE_URL`              | Application PostgreSQL connection             |
| `PAYFLOW_TEST_DATABASE_URL` | Dedicated PostgreSQL test database connection |

Example test configuration:

```env
PAYFLOW_TEST_DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/payflow_test
```

Keep credentials and secrets in environment variables. Never commit real credentials to GitHub.

## Database Migrations

PayFlow uses Alembic to manage database schema changes.

After configuring the application database connection, apply the available migrations with:

```bash
alembic upgrade head
```

To inspect the current migration revision:

```bash
alembic current
```

To view migration history:

```bash
alembic history
```

Database migrations should be reviewed and tested before being applied to any shared or production database.

## Engineering Decisions

Important design principles explored throughout this project:

1. **Separation of concerns:** Workflow coordination, business logic, persistence, and background processing have distinct responsibilities.
2. **Explicit transaction ownership:** Repositories do not independently commit business transactions.
3. **Concurrency safety:** Database locking and conditional updates protect shared state.
4. **Stale-worker protection:** Ownership validation and fencing tokens prevent outdated workers from finalizing protected work.
5. **At-least-once delivery:** Duplicate delivery is expected and handled through consumer idempotency.
6. **Failure visibility:** Errors and failed operations should be observable rather than silently ignored.
7. **Recovery-oriented design:** Failures should leave the system in a state that can be safely inspected and recovered.

## Current Limitations

PayFlow is an ongoing backend engineering project. It is not a production payment platform.

Current limitations include:

- No production message broker or publisher adapter is configured.
- The Outbox publisher worker is intentionally disabled.
- Database connection and statement timeout hardening remains pending.
- Multi-process maintenance coordination requires a dedicated worker deployment or distributed coordination mechanism.
- Production observability, load testing, and deployment hardening remain future work.

**Do not use this project to process real financial transactions.**

## Roadmap

- [x] Payment workflow architecture
- [x] Payment idempotency
- [x] Transaction management
- [x] Background job processing
- [x] Concurrent job claiming
- [x] Lease-based ownership
- [x] Fencing-token protection
- [x] Expired job recovery
- [x] Transactional Outbox Pattern
- [x] Idempotent event consumption
- [x] Outbox maintenance
- [x] FastAPI maintenance-worker lifecycle integration
- [ ] Production message broker integration
- [ ] Database connection and statement timeout configuration
- [ ] Dedicated background worker deployment
- [ ] Structured logging, metrics, and observability
- [ ] Load and stress testing
- [ ] Production deployment hardening

---

## Project Status

PayFlow is an ongoing backend engineering project focused on payment automation, reliability, and distributed systems.

**Built with Python, FastAPI, and PostgreSQL.**

[View the repository on GitHub](https://github.com/SanjitDash758/payflow)
