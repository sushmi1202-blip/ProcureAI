from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.schemas.supplier import SupplierCreate, SupplierPage, SupplierResponse, SupplierStatus, SupplierUpdate
from app.schemas.supplier_comparison import ComparisonDetail, ComparisonPage, ComparisonSort, RiskLevel
from app.security import DbSession, WorkspaceAccess, require_workspace_permission
from app.services import supplier_comparison_service, supplier_service


router = APIRouter(prefix="/api/v1/suppliers", tags=["Suppliers"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("suppliers:read"))]
ManageAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("suppliers:manage"))]
SupplierId = Annotated[int, Path(gt=0)]


@router.get("", response_model=SupplierPage)
def list_suppliers(
    access: ReadAccess, db: DbSession,
    q: Annotated[str | None, Query(max_length=160)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    supplier_status: Annotated[SupplierStatus | None, Query(alias="status")] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    rows, total = supplier_service.list_suppliers(
        db, access.workspace_id, q=q, category=category,
        supplier_status=supplier_status, offset=offset, limit=limit,
    )
    return SupplierPage(items=rows, total=total, offset=offset, limit=limit)


@router.post("", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(payload: SupplierCreate, access: ManageAccess, db: DbSession):
    return supplier_service.create_supplier(db, access.workspace_id, payload)


@router.get("/comparison", response_model=ComparisonPage)
def compare_suppliers(
    access: ReadAccess, db: DbSession,
    quotation_id: Annotated[int | None, Query(gt=0)] = None,
    q: Annotated[str | None, Query(max_length=160)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    supplier_status: Annotated[SupplierStatus | None, Query(alias="status")] = None,
    risk: RiskLevel | None = None,
    sort: ComparisonSort = "score",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    rows, method = supplier_comparison_service.load_comparisons(db, access.workspace_id, quotation_id)
    items, total = supplier_comparison_service.filter_sort_page(
        rows, q=q, category=category, status=supplier_status, risk=risk, sort=sort, offset=offset, limit=limit,
    )
    return ComparisonPage(anchor_quotation_id=quotation_id, method=method, items=items, total=total, offset=offset, limit=limit)


@router.get("/{id}/comparison", response_model=ComparisonDetail)
def compare_supplier(id: SupplierId, access: ReadAccess, db: DbSession,
                     quotation_id: Annotated[int | None, Query(gt=0)] = None):
    rows, method = supplier_comparison_service.load_comparisons(db, access.workspace_id, quotation_id)
    supplier = next((row for row in rows if row.supplier_id == id), None)
    if supplier is None:
        raise HTTPException(404, "Supplier not found")
    return ComparisonDetail(anchor_quotation_id=quotation_id, method=method, supplier=supplier)


@router.get("/{id}", response_model=SupplierResponse)
def view_supplier(id: SupplierId, access: ReadAccess, db: DbSession):
    return supplier_service.get_supplier(db, access.workspace_id, id)


@router.patch("/{id}", response_model=SupplierResponse)
def patch_supplier(id: SupplierId, payload: SupplierUpdate, access: ManageAccess, db: DbSession):
    return supplier_service.update_supplier(db, access.workspace_id, id, payload)
