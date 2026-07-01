import random
import uuid
from locust import HttpUser, task, between, events

class RateLimiterUser(HttpUser):
    # Short wait time to simulate heavy concurrent load
    wait_time = between(0.01, 0.1)

    def on_start(self):
        # Assign a random client ID and tier on startup
        self.client_uuid = uuid.uuid4().hex[:8]
        self.tier = random.choices(["free", "paid", "admin"], weights=[0.6, 0.3, 0.1])[0]
        
        # Configure headers matching their tier
        self.headers = {
            "X-API-Key": f"key-{self.tier}-{self.client_uuid}",
            "X-Tier": self.tier
        }

    @task(5)
    def access_protected_resource(self):
        """Simulate hitting the protected API endpoint."""
        with self.client.get(
            "/api/resource", 
            headers=self.headers, 
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            elif response.status_code == 429:
                # A 429 is an expected result for rate limiting, not a server failure
                response.success()
            else:
                response.failure(f"Unexpected status code: {response.status_code}")

    @task(1)
    def view_policy(self):
        """Simulate looking up the policy definition."""
        self.client.get(f"/api/policy/{self.tier}", headers=self.headers)
