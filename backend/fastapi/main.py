import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import Base, engine
from routers import (
    adoptions,
    admin,
    ai,
    analytics,
    animals,
    auth,
    cases,
    donations,
    ngos,
    uploads,
    users,
    veterinarians,
    volunteers,
    vets,
)
from services.ws_broadcaster import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables verified / created.")
    except Exception as e:
        logger.warning(f"Database table verification note: {e}")
    yield
    await engine.dispose()


app = FastAPI(
    title="Karuṇā Animal Rescue API",
    version="2.0.0",
    description="Unified API for the Karuṇā animal rescue platform, AI Diagnostic Services & TomTom Geolocation",
    lifespan=lifespan,
)

origins = settings.allowed_origins_list or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api"


@app.get("/api/health")
async def health_check():
    # Platform health — must be registered before the AI router so it wins
    # over the AI service health probe (Spring parity: /api/ai/health is AI).
    return {"status": "ok", "localAiServiceEnabled": True}


app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(cases.router, prefix=API_PREFIX)
app.include_router(donations.router, prefix=API_PREFIX)
app.include_router(adoptions.router, prefix=API_PREFIX)
app.include_router(users.router, prefix=API_PREFIX)
app.include_router(volunteers.router, prefix=API_PREFIX)
app.include_router(animals.router, prefix=API_PREFIX)
app.include_router(ngos.router, prefix=API_PREFIX)
app.include_router(veterinarians.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(uploads.router, prefix=API_PREFIX)

# AI + geolocation routers register both prefixed and root paths
app.include_router(ai.router, prefix=API_PREFIX)
app.include_router(vets.router, prefix=API_PREFIX)

app.include_router(ai.router)
app.include_router(vets.router)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


uploads.mount_static(app)
