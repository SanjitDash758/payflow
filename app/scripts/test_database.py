from app.core.database import SessionLocal
from app.repositories.customer_repository import CustomerRepository


db = SessionLocal()

try:

    customer_repo = CustomerRepository(db)

    customer = customer_repo.create(
        name="Karim Ahmed",
        email="Karim@example.com"
    )

    db.commit()

    print("Customer created successfully!")
    print("Customer ID:", customer.id)
    print("Customer Name:", customer.name)

except Exception as error:

    db.rollback()

    print("Database operation failed:", error)

finally:

    db.close()