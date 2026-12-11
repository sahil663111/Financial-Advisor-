from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.database import connect_to_mongodb, close_mongodb_connection

# Routers
from app.auth.router import router as auth_router
from app.individual.dashboard.router import router as dashboard_router
from app.individual.income.router import router as income_router
from app.individual.expenses.router import router as expenses_router
from app.individual.investments.router import router as investments_router
from app.individual.credit.router import router as credit_router
from app.individual.tax.router import router as tax_router
from app.individual.goals.router import router as goals_router
from app.individual.retirement.router import router as retirement_router
from app.individual.financial_health.router import router as financial_health_router
from app.individual.ai.router import router as ai_router
from app.individual.recommendations.router import router as recommendations_router
from app.individual.budgets.router import router as budgets_router
from app.individual.subscriptions.router import router as subscriptions_router
from app.individual.net_worth.router import router as net_worth_router
from app.individual.ai_lab.router import router as ai_lab_router
from app.individual.simulations.router import router as simulations_router
from app.business.router import router as business_router
from app.twin.router import router as twin_router
from app.jarvis.router import router as jarvis_router


import asyncio
from app.business.ai.scheduler import start_ai_summary_scheduler
from app.jarvis.alerts import run_proactive_worker_loop

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    await connect_to_mongodb()
    
    # Start background AI summary & durable JARVIS proactive alert workers
    from app.database import db
    scheduler_task = asyncio.create_task(start_ai_summary_scheduler(db))
    proactive_task = asyncio.create_task(run_proactive_worker_loop(db, interval_seconds=60))
    
    yield
    
    scheduler_task.cancel()
    proactive_task.cancel()
    await close_mongodb_connection()


# Rate limiter
limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])

app = FastAPI(
    title="AI Financial OS",
    description="AI-powered Financial Advisor — Individual & Business",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT == "development" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT == "development" else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-Access-Token"],
)

# ─── API Routes ───────────────────────────────────────────────────────────────
API_V1 = "/api/v1"

app.include_router(auth_router, prefix=API_V1)

# Individual
app.include_router(dashboard_router, prefix=f"{API_V1}/individual")
app.include_router(income_router, prefix=f"{API_V1}/individual")
app.include_router(expenses_router, prefix=f"{API_V1}/individual")
app.include_router(investments_router, prefix=f"{API_V1}/individual")
app.include_router(credit_router, prefix=f"{API_V1}/individual")
app.include_router(tax_router, prefix=f"{API_V1}/individual")
app.include_router(goals_router, prefix=f"{API_V1}/individual")
app.include_router(retirement_router, prefix=f"{API_V1}/individual")
app.include_router(financial_health_router, prefix=f"{API_V1}/individual")
app.include_router(ai_router, prefix=f"{API_V1}/individual")
app.include_router(recommendations_router, prefix=f"{API_V1}/individual")
app.include_router(budgets_router, prefix=f"{API_V1}/individual")
app.include_router(subscriptions_router, prefix=f"{API_V1}/individual")
app.include_router(net_worth_router, prefix=f"{API_V1}/individual")
app.include_router(ai_lab_router, prefix=f"{API_V1}/individual")
app.include_router(simulations_router, prefix=f"{API_V1}/individual")

# Business
app.include_router(business_router, prefix=f"{API_V1}")

# Personal-Business Financial Twin
app.include_router(twin_router, prefix=f"{API_V1}")

# JARVIS Intelligent System Controller
app.include_router(jarvis_router, prefix=f"{API_V1}")


@app.get("/")
async def root():
    return {
        "name": "AI Financial OS API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
