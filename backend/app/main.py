from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers.auth import router as auth_router
from app.routers.boms import router as boms_router
from app.routers.dashboard import router as dashboard_router
from app.routers.health import router as health_router
from app.routers.purchase_orders import router as purchase_orders_router
from app.routers.quotations import router as quotations_router
from app.routers.risks import router as risks_router
from app.routers.settings import router as settings_router
from app.routers.suppliers import router as suppliers_router
from app.upload_limits import BomUploadLimitMiddleware


app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(BomUploadLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(suppliers_router)
app.include_router(boms_router)
app.include_router(quotations_router)
app.include_router(purchase_orders_router)
app.include_router(risks_router)
app.include_router(dashboard_router)
app.include_router(settings_router)


@app.exception_handler(RequestValidationError)
async def sanitize_auth_validation_errors(request: Request, exc: RequestValidationError):
    if request.url.path.startswith(("/api/v1/auth/", "/api/v1/settings/")):
        # FastAPI's default validation errors may include the submitted input.
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors}, headers={"Cache-Control": "no-store"})
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def prevent_auth_response_caching(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/v1/auth/", "/api/v1/settings/", "/api/v1/dashboard/")):
        response.headers["Cache-Control"] = "no-store"
    return response
