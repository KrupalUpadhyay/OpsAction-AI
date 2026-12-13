from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.api.router import router as api_router
from app.data.documents import MAX_DOCUMENT_BYTES
from app.data.ingestion import MAX_FILE_SIZE_BYTES

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)


@app.middleware("http")
async def enforce_upload_content_length(request: Request, call_next):
    path = request.url.path
    if request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        if path.endswith("/datasets"):
            maximum = MAX_FILE_SIZE_BYTES + 128 * 1024
        elif path.endswith("/documents"):
            maximum = MAX_DOCUMENT_BYTES + 128 * 1024
        else:
            maximum = None
        content_length = request.headers.get("content-length")
        if maximum is not None and content_length:
            try:
                if int(content_length) > maximum:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Upload exceeds the request size limit"},
                    )
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid content length"},
                )
    return await call_next(request)

app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX
)

@app.get("/")
async def root():
    return {
        "message": "Welcome to OpsAction AI",
        "version": settings.APP_VERSION,
        "status": "running",
    }
