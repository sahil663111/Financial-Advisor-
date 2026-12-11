"""
Locust load and scalability test for AI Financial OS API.

Run headless smoke test against local uvicorn server:
  locust -f locustfile.py --host http://127.0.0.1:8000 --headless -u 15 -r 5 -t 15s
"""
import uuid
from locust import HttpUser, between, task


class FinancialOSUser(HttpUser):
    wait_time = between(0.2, 0.8)

    def on_start(self) -> None:
        email = f"load_{uuid.uuid4().hex[:10]}@example.com"
        password = "LoadTestPassword!123"
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "full_name": "Load Tester",
                "account_type": "INDIVIDUAL",
            },
            name="/api/v1/auth/register",
        )
        self.headers = {}
        if reg.status_code in (200, 201):
            token = reg.json().get("access_token")
            if token:
                self.headers = {"Authorization": f"Bearer {token}"}
        if not self.headers:
            login = self.client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
                name="/api/v1/auth/login",
            )
            if login.status_code == 200:
                token = login.json().get("access_token")
                if token:
                    self.headers = {"Authorization": f"Bearer {token}"}

    @task(2)
    def health_check(self) -> None:
        self.client.get("/health", name="/health")

    @task(3)
    def nlp_parse(self) -> None:
        if not self.headers:
            return
        self.client.post(
            "/api/v1/individual/ai-lab/nlp/parse",
            json={"text": "Spent 450 rs on Swiggy dinner via UPI"},
            headers=self.headers,
            name="/api/v1/individual/ai-lab/nlp/parse",
        )

    @task(2)
    def simulations_baseline(self) -> None:
        if not self.headers:
            return
        self.client.get(
            "/api/v1/individual/simulations/baseline",
            headers=self.headers,
            name="/api/v1/individual/simulations/baseline",
        )

    @task(1)
    def langgraph_cashflow(self) -> None:
        if not self.headers:
            return
        self.client.post(
            "/api/v1/individual/ai-lab/langgraph/run",
            json={"query": "Check my monthly savings and active budgets", "focus_mode": "CASHFLOW"},
            headers=self.headers,
            name="/api/v1/individual/ai-lab/langgraph/run",
        )

    @task(2)
    def jarvis_capabilities(self) -> None:
        if not self.headers:
            return
        self.client.get(
            "/api/v1/jarvis/capabilities",
            headers=self.headers,
            name="/api/v1/jarvis/capabilities",
        )

    @task(2)
    def jarvis_command_summary(self) -> None:
        if not self.headers:
            return
        self.client.post(
            "/api/v1/jarvis/commands",
            json={
                "text": "How much did I spend this month?",
                "frontend_context": {
                    "page_key": "individual_dashboard",
                    "current_path": "/individual/dashboard",
                    "filters": {},
                },
            },
            headers=self.headers,
            name="/api/v1/jarvis/commands",
        )
