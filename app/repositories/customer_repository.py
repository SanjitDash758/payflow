from sqlalchemy.orm import Session
from sqlalchemy import select 
from app.models.customer import Customer


class CustomerRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(self, name: str, email: str):

        customer = Customer(
            name=name,
            email=email
        )

        self.db.add(customer)

        self.db.flush()

        return customer

    def get_by_id(self, customer_id: int):

        statement = select(Customer).where(
            Customer.id == customer_id
        )
        return self.db.scalars(statement).first()

    def get_by_email(self, email: str):

        statement = select(Customer).where(
            Customer.email == customer_email
        )
        return self.db.scalars(statement).first()