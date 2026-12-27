
from sqlalchemy.orm import Session

from app.repositories.job_repository import JobRepository


class JobMaintenanceService:

    def __init__(self, db: Session):
        self.db = db
        self.job_repo = JobRepository(db)

    def finalize_exhausted_jobs(
        self,
        batch_size: int = 100,
    ) -> int:

        if batch_size <= 0:
            raise ValueError("Batch size must be positive.")

        total_finalized = 0

        while True:

            with self.db.begin():

                finalized_count = (
                    self.job_repo.finalize_exhausted_jobs(
                        batch_size=batch_size
                    )
                )

            total_finalized += finalized_count

            if finalized_count == 0:
                break

        return total_finalized
