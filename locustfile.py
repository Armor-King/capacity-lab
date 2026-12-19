"""Optional closed-loop exploratory client."""
from locust import HttpUser, task, constant


class TransactionUser(HttpUser):
    wait_time = constant(0)

    @task
    def transaction(self):
        self.client.get("/transaction")
