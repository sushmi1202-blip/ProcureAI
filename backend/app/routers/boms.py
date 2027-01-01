from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.schemas.bom import BomDetail, BomImportRequest, BomPage, BomPreviewResponse
from app.security import CurrentSession, DbSession, WorkspaceAccess, require_workspace_permission
from app.services import bom_service
from app.services.bom_parser import BomFileError, MAX_FILE_BYTES, validate_file_metadata


router = APIRouter(prefix="/api/v1/boms", tags=["BOMs"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("boms:read"))]
WriteAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("boms:write"))]
CSRF_DOC = {"parameters": [{
    "name": "X-CSRF-Token", "in": "header", "required": True,
    "schema": {"type": "string"}, "description": "Token returned by login or /api/v1/auth/csrf.",
}]}


@router.post("/preview", response_model=BomPreviewResponse, openapi_extra={**CSRF_DOC,
    "requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["file"], "properties": {
            "file": {"type": "string", "format": "binary"},
        }},
    }}},
})
async def preview(request: Request, access: WriteAccess, auth: CurrentSession, db: DbSession):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(status_code=415, detail="Expected a multipart file upload")
    parser = MultiPartParser(request.headers, request.stream(), max_files=1, max_fields=0)
    try:
        form = await parser.parse()
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(status_code=422, detail="Provide one file field")
        filename, suffix = validate_file_metadata(file.filename, file.content_type)
        data = await file.read(MAX_FILE_BYTES + 1)
    except (MultiPartException, MultipartParseError, ValueError) as exc:
        if isinstance(exc, BomFileError):
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        raise HTTPException(status_code=400, detail="Invalid multipart upload") from exc
    finally:
        # Starlette also tracks unfinished files here when a multipart body is malformed.
        for temporary_file in parser._files_to_close_on_error:
            temporary_file.close()
    return await run_in_threadpool(bom_service.preview_bom, db, access.workspace_id, auth.user.id, filename, suffix, data)


@router.post("/import", response_model=BomDetail, status_code=status.HTTP_201_CREATED, openapi_extra=CSRF_DOC)
def import_bom(payload: BomImportRequest, access: WriteAccess, auth: CurrentSession, db: DbSession):
    return bom_service.import_bom(db, access.workspace_id, auth.user.id, payload)


@router.get("", response_model=BomPage)
def list_boms(
    access: ReadAccess, db: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    items, total = bom_service.list_boms(db, access.workspace_id, offset, limit)
    return BomPage(items=items, total=total, offset=offset, limit=limit)


@router.get("/{id}", response_model=BomDetail)
def view_bom(id: Annotated[int, Path(gt=0)], access: ReadAccess, db: DbSession):
    return bom_service.get_bom(db, access.workspace_id, id)
