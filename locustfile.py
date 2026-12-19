"""Optional closed-loop exploratory client."""

from locust import HttpUser, constant, task


class TransactionUser(HttpUser):
    wait_time = constant(0)

    @task
    def transaction(self):
        self.client.get("/transaction")
