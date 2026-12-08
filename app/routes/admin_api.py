"""Administrator-only REST APIs with strict RBAC and audit logging."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analytics.evaluation_metrics import EvaluationMetrics
from app.config import get_settings
from app.core.permissions import record_audit_log, require_admin, verify_csrf
from app.core.security import hash_password, validate_password_strength
from app.core.sessions import revoke_all_user_sessions
from app.crawlers.csv_importer import CSVImporter
from app.database import get_db
from app.forecasting.forecast_engine import ForecastEngine
from app.models.auth import Role, User, UserRole
from app.models.market import Commodity, CommodityAlias, CommodityCategory, District, Mandi, State
from app.models.operations import (
    ApplicationSetting,
    AuditLog,
    DataSource,
    ForecastMetricRecord,
    IngestionBatch,
    ModelRegistry,
    RejectedRecord,
    ScrapingLog,
)
from app.models.workspace import Watchlist
from app.services.pipeline_service import PipelineService
from app.services.report_generator import ReportGenerator
from app.services.scheduler_service import pipeline_scheduler
from app.storage.mandi_history_store import MandiHistoryStore

router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


class UserUpdateSchema(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[Literal["farmer", "trader", "admin"]] = None


class AdminUserCreateSchema(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: str = Field(min_length=5, max_length=120)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["farmer", "trader", "admin"] = "farmer"


class AliasCreateSchema(BaseModel):
    commodity_name: str
    alias_text: str = Field(min_length=2, max_length=120)
    language: str = "en"


class TrainModelSchema(BaseModel):
    commodity_name: str = "Onion"
    market_name: str = "Lasalgaon APMC"
    horizon_days: int = Field(default=7, ge=1, le=14)


class SettingsUpdateSchema(BaseModel):
    arbitrage_threshold_pct: Optional[float] = Field(default=None, ge=0, le=100)
    volatility_low_pct: Optional[float] = Field(default=None, ge=0, le=50)
    volatility_high_pct: Optional[float] = Field(default=None, ge=1, le=100)


class CommodityCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    commodity_code: str = Field(min_length=2, max_length=32)
    category_name: str
    hindi_name: Optional[str] = None
    gujarati_name: Optional[str] = None
    spoilage_risk_pct_per_day: float = Field(default=0.5, ge=0, le=50)


class MandiCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    market_code: str = Field(min_length=2, max_length=32)
    state_name: str
    district_name: str = Field(min_length=2, max_length=80)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


@router.get("/users")
def list_users(
    search: Optional[str] = None,
    role: Optional[str] = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    out = []
    for u in users:
        if search and search.lower() not in u.username.lower() and search.lower() not in u.email.lower() and search.lower() not in u.full_name.lower():
            continue
        if role and role.lower() not in {r.lower() for r in u.role_names}:
            continue
        out.append(
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "full_name": u.full_name,
                "roles": u.role_names,
                "primary_role": u.primary_role,
                "is_active": u.is_active,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat(),
            }
        )
    return {"items": out}


@router.post("/users", status_code=201)
def create_user_by_admin(
    payload: AdminUserCreateSchema,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    """Allow an administrator to provision a Farmer, Trader, or Admin account."""
    settings = get_settings()
    ok, msg = validate_password_strength(payload.password, settings.PASSWORD_MIN_LENGTH)
    if not ok:
        raise HTTPException(status_code=422, detail=msg)

    username = payload.username.strip()
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    if db.query(User).filter((User.username == username) | (User.email == email)).first():
        raise HTTPException(status_code=409, detail="Username or email already exists.")

    role_obj = db.query(Role).filter(Role.name == payload.role).first()
    if not role_obj:
        role_obj = Role(name=payload.role, description=f"{payload.role.title()} role")
        db.add(role_obj)
        db.flush()

    user = User(
        username=username,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role_obj.id))
    db.add(Watchlist(user_id=user.id, name=f"{user.full_name} Watchlist"))
    db.commit()
    record_audit_log(
        db,
        action="admin_user_created",
        resource=f"user:{user.username}",
        user=admin,
        ip_address=request.client.host if request.client else None,
        details=f"role={payload.role}",
    )
    return {"id": user.id, "username": user.username, "primary_role": payload.role}


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateSchema,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    active_admins = (
        db.query(User)
        .join(UserRole, User.id == UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .filter(Role.name == "admin", User.is_active.is_(True))
        .all()
    )
    is_target_active_admin = target.has_role("admin") and target.is_active

    if is_target_active_admin and len(active_admins) <= 1:
        if payload.is_active is False or (payload.role is not None and payload.role != "admin"):
            raise HTTPException(
                status_code=400,
                detail="Cannot deactivate or demote the last active administrator.",
            )

    if payload.is_active is not None:
        target.is_active = payload.is_active
        if not payload.is_active:
            revoke_all_user_sessions(db, target.id)

    if payload.role is not None:
        role_obj = db.query(Role).filter(Role.name == payload.role).first()
        if not role_obj:
            raise HTTPException(status_code=404, detail="Role not found.")
        db.query(UserRole).filter(UserRole.user_id == target.id).delete()
        db.add(UserRole(user_id=target.id, role_id=role_obj.id))

    db.commit()
    client_ip = request.client.host if request.client else "unknown"
    record_audit_log(
        db,
        action="admin_user_updated",
        resource=f"user:{target.username}",
        user=admin,
        ip_address=client_ip,
        details=f"is_active={target.is_active}, role={payload.role}",
    )
    return {"message": "User updated successfully."}


@router.post("/aliases")
def add_commodity_alias(
    payload: AliasCreateSchema,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    comm = db.query(Commodity).filter(Commodity.name == payload.commodity_name).first()
    if not comm:
        raise HTTPException(status_code=404, detail="Commodity not found.")
    alias_clean = payload.alias_text.strip().lower()
    if db.query(CommodityAlias).filter(CommodityAlias.alias_text == alias_clean).first():
        raise HTTPException(status_code=409, detail="Alias already exists.")
    db.add(CommodityAlias(commodity_id=comm.id, alias_text=alias_clean, language=payload.language))
    db.commit()
    record_audit_log(db, "alias_created", f"alias:{alias_clean}", user=admin, ip_address=request.client.host if request.client else None)
    return {"message": f"Alias '{alias_clean}' mapped to {comm.name}."}


@router.post("/collect-data")
def trigger_data_collection(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    """Trigger permitted data-source synchronization cycle."""
    res = PipelineService().run_collection_cycle(db, triggered_by=f"admin:{admin.username}")
    record_audit_log(
        db,
        action="data_collection_triggered",
        resource="pipeline",
        user=admin,
        ip_address=request.client.host if request.client else None,
        details=str(res.get("failures") or "ok"),
    )
    return res


async def _read_bounded_upload(file: UploadFile) -> bytes:
    """Read uploaded file in chunks and abort early if it exceeds MAX_UPLOAD_SIZE."""
    max_bytes = get_settings().MAX_UPLOAD_SIZE
    chunks = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded file exceeds maximum limit of {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/import-data")
async def import_csv_or_excel(
    request: Request,
    file: UploadFile = File(...),
    data_mode: str = "demo",
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    """Securely validate and ingest an uploaded CSV or macro-free XLSX file."""
    content = await _read_bounded_upload(file)
    importer = CSVImporter()
    saved_path = importer.validate_upload_file(file.filename or "", content)
    raw_records = importer.parse_file(saved_path, source_name="Admin CSV/Excel Upload")
    mode = "real" if data_mode == "real" else "demo"
    res = PipelineService().ingest_records(
        db,
        raw_records,
        source_name="Admin CSV/Excel Upload",
        data_mode=mode,
        triggered_by=f"admin:{admin.username}",
    )
    record_audit_log(
        db,
        action="dataset_imported",
        resource=f"batch:{res['batch_id']}",
        user=admin,
        ip_address=request.client.host if request.client else None,
        details=f"raw={res['raw_count']} appended={res['appended_count']} rejected={res['rejected_count']}",
    )
    return res


@router.get("/rejected-records")
def list_rejected_records(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.query(RejectedRecord).order_by(RejectedRecord.created_at.desc()).limit(100).all()
    return {
        "items": [
            {
                "id": r.id,
                "batch_id": r.batch_id,
                "source_name": r.source_name,
                "rejection_reason": r.rejection_reason,
                "raw_payload": r.raw_payload,
                "resolved": r.resolved,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/rejected-records/{record_id}/resolve")
def resolve_rejected_record(
    record_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    row = db.query(RejectedRecord).filter(RejectedRecord.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Rejected record not found.")
    row.resolved = True
    db.commit()
    record_audit_log(db, "rejected_record_resolved", f"rejected:{record_id}", user=admin)
    return {"message": "Marked as resolved."}


@router.post("/train-model")
def trigger_model_training(
    payload: TrainModelSchema,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    df = MandiHistoryStore().query_prices(data_mode="demo", commodity_name=payload.commodity_name, market_name=payload.market_name)
    res = ForecastEngine().train_and_evaluate(
        db=db,
        df=df,
        commodity_name=payload.commodity_name,
        market_name=payload.market_name,
        horizon_days=payload.horizon_days,
    )
    record_audit_log(
        db,
        action="forecast_models_trained",
        resource=f"{payload.commodity_name}:{payload.market_name}",
        user=admin,
        ip_address=request.client.host if request.client else None,
    )
    return res


@router.post("/benchmark")
def run_storage_benchmark(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    ev = EvaluationMetrics()
    res = ev.measure_parquet_throughput_benchmark(sample_size=1000)
    record_audit_log(db, "parquet_benchmark_run", "storage", user=admin, details=str(res))
    return res


@router.get("/logs")
def get_system_logs(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    scraping = db.query(ScrapingLog).order_by(ScrapingLog.created_at.desc()).limit(40).all()
    audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(60).all()
    batches = db.query(IngestionBatch).order_by(IngestionBatch.created_at.desc()).limit(30).all()
    sources = db.query(DataSource).all()
    return {
        "scraping_logs": [
            {
                "id": s.id,
                "source_name": s.source_name,
                "status": s.status,
                "records_fetched": s.records_fetched,
                "duration_sec": s.duration_sec,
                "error_message": s.error_message,
                "created_at": s.created_at.isoformat(),
            }
            for s in scraping
        ],
        "audit_logs": [
            {
                "id": a.id,
                "username": a.username,
                "action": a.action,
                "resource": a.resource,
                "status": a.status,
                "ip_address": a.ip_address,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
        "ingestion_batches": [
            {
                "batch_id": b.batch_id,
                "source_name": b.source_name,
                "raw_count": b.raw_count,
                "valid_count": b.valid_count,
                "duplicate_count": b.duplicate_count,
                "rejected_count": b.rejected_count,
                "throughput_rec_per_sec": b.throughput_rec_per_sec,
                "created_at": b.created_at.isoformat(),
            }
            for b in batches
        ],
        "data_sources": [
            {
                "id": d.id,
                "name": d.name,
                "source_type": d.source_type,
                "base_url": d.base_url,
                "is_enabled": d.is_enabled,
                "data_mode": d.data_mode,
                "last_status": d.last_status,
                "last_sync_at": d.last_sync_at.isoformat() if d.last_sync_at else None,
            }
            for d in sources
        ],
    }


@router.patch("/data-sources/{source_id}")
def toggle_data_source(
    source_id: int,
    is_enabled: bool,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    src = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Data source not found.")
    src.is_enabled = is_enabled
    db.commit()
    record_audit_log(db, "data_source_toggled", f"source:{src.name}", user=admin, details=f"is_enabled={is_enabled}")
    return {"message": f"{src.name} {'enabled' if is_enabled else 'disabled'}."}


@router.get("/jobs")
def get_scheduler_jobs(_admin: User = Depends(require_admin)):
    return {"jobs": pipeline_scheduler.get_jobs_status()}


@router.get("/settings")
def get_app_settings(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.query(ApplicationSetting).all()
    return {"items": [{"key": r.key, "value": r.value, "description": r.description} for r in rows]}


@router.put("/settings")
def update_app_settings(
    payload: SettingsUpdateSchema,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    updates = {
        "arbitrage_threshold_pct": payload.arbitrage_threshold_pct,
        "volatility_low_pct": payload.volatility_low_pct,
        "volatility_high_pct": payload.volatility_high_pct,
    }
    for k, v in updates.items():
        if v is not None:
            row = db.query(ApplicationSetting).filter(ApplicationSetting.key == k).first()
            if row:
                row.value = str(v)
            else:
                db.add(ApplicationSetting(key=k, value=str(v)))
    db.commit()
    record_audit_log(db, "settings_updated", "application_settings", user=admin, details=str(updates))
    return {"message": "Application settings updated."}


@router.get("/commodities")
def admin_list_commodities(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.query(Commodity).order_by(Commodity.name.asc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "commodity_code": c.commodity_code,
                "name": c.name,
                "category": c.category.name if c.category else "General",
                "is_active": c.is_active,
            }
            for c in rows
        ]
    }


@router.post("/commodities", status_code=201)
def admin_create_commodity(
    payload: CommodityCreateSchema,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    if db.query(Commodity).filter((Commodity.name == payload.name.strip()) | (Commodity.commodity_code == payload.commodity_code.strip())).first():
        raise HTTPException(status_code=409, detail="Commodity with that name or code already exists.")
    cat = db.query(CommodityCategory).filter(CommodityCategory.name == payload.category_name).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    slug = payload.name.strip().lower().replace(" ", "_")
    svg_rel = f"/static/images/commodities/{slug}.svg"
    if not (get_settings().base_dir / "app" / "static" / "images" / "commodities" / f"{slug}.svg").exists():
        svg_rel = "/static/images/branding/logo-compact.svg"
    c = Commodity(
        commodity_code=payload.commodity_code.strip().upper(),
        name=payload.name.strip(),
        category_id=cat.id,
        hindi_name=payload.hindi_name,
        gujarati_name=payload.gujarati_name,
        spoilage_risk_pct_per_day=payload.spoilage_risk_pct_per_day,
        image_path=svg_rel,
        is_active=True,
    )
    db.add(c)
    db.commit()
    record_audit_log(db, "commodity_created", f"commodity:{c.name}", user=admin)
    return {"id": c.id, "name": c.name}


@router.patch("/commodities/{commodity_id}")
def admin_toggle_commodity(
    commodity_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    c = db.query(Commodity).filter(Commodity.id == commodity_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commodity not found.")
    c.is_active = is_active
    db.commit()
    record_audit_log(db, "commodity_toggled", f"commodity:{c.name}", user=admin, details=f"is_active={is_active}")
    return {"message": "Commodity status updated."}


@router.get("/mandis")
def admin_list_mandis(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.query(Mandi).order_by(Mandi.name.asc()).all()
    return {
        "items": [
            {
                "id": m.id,
                "market_code": m.market_code,
                "name": m.name,
                "state": m.state.name if m.state else "",
                "district": m.district.name if m.district else "",
                "is_active": m.is_active,
            }
            for m in rows
        ]
    }


@router.post("/mandis", status_code=201)
def admin_create_mandi(
    payload: MandiCreateSchema,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    if db.query(Mandi).filter(Mandi.market_code == payload.market_code.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Mandi market_code already exists.")
    st = db.query(State).filter(State.name == payload.state_name).first()
    if not st:
        raise HTTPException(status_code=404, detail="State not found.")
    dist = db.query(District).filter(District.state_id == st.id, District.name == payload.district_name.strip()).first()
    if not dist:
        dist = District(state_id=st.id, name=payload.district_name.strip())
        db.add(dist)
        db.flush()
    m = Mandi(
        market_code=payload.market_code.strip().upper(),
        name=payload.name.strip(),
        state_id=st.id,
        district_id=dist.id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        coordinates_verified=False,
        is_active=True,
        is_demo=True,
    )
    db.add(m)
    db.commit()
    record_audit_log(db, "mandi_created", f"mandi:{m.name}", user=admin)
    return {"id": m.id, "name": m.name}


@router.patch("/mandis/{mandi_id}")
def admin_toggle_mandi(
    mandi_id: int,
    is_active: bool,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    m = db.query(Mandi).filter(Mandi.id == mandi_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Mandi not found.")
    m.is_active = is_active
    db.commit()
    record_audit_log(db, "mandi_toggled", f"mandi:{m.name}", user=admin, details=f"is_active={is_active}")
    return {"message": "Mandi status updated."}


@router.post("/preview-import")
async def preview_csv_or_excel(
    file: UploadFile = File(...),
    _admin: User = Depends(require_admin),
    _csrf: None = Depends(verify_csrf),
):
    """Validate and preview uploaded CSV/XLSX records before ingestion."""
    content = await _read_bounded_upload(file)
    importer = CSVImporter()
    saved_path = importer.validate_upload_file(file.filename or "", content)
    raw_records = importer.parse_file(saved_path, source_name="Preview")
    pipeline = PipelineService()
    normalized = pipeline.normalize_raw_records(raw_records)
    valid_records, rejected_records = pipeline.validator.validate_batch(normalized)
    return {
        "total_rows": len(raw_records),
        "valid_count": len(valid_records),
        "rejected_count": len(rejected_records),
        "preview_valid": [
            {
                "reporting_date": str(r["reporting_date"]),
                "commodity_name": r["commodity_name"],
                "market_name": r["market_name"],
                "grade": r["grade"],
                "modal_price": r["modal_price"],
            }
            for r in valid_records[:12]
        ],
        "preview_rejected": [
            {"reason": r["rejection_reason"], "raw": str(r["raw_payload"])[:160]}
            for r in rejected_records[:10]
        ],
    }


@router.get("/export-dataset")
def export_full_dataset(data_mode: str = "demo", _admin: User = Depends(require_admin)):
    mode = "real" if data_mode == "real" else "demo"
    df = MandiHistoryStore().query_prices(data_mode=mode, limit=5000)
    data = ReportGenerator.to_csv_bytes(df)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="agrimandi_{mode}_dataset.csv"'},
    )


@router.get("/models")
def list_trained_models(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    regs = db.query(ModelRegistry).order_by(ModelRegistry.trained_at.desc()).limit(50).all()
    store = MandiHistoryStore()
    return {
        "storage": {
            "demo_bytes": store.get_storage_size_bytes("demo"),
            "real_bytes": store.get_storage_size_bytes("real"),
        },
        "items": [
            {
                "model_key": r.model_key,
                "model_name": r.model_name,
                "commodity_name": r.commodity_name,
                "market_name": r.market_name,
                "training_rows": r.training_rows,
                "trained_at": r.trained_at.isoformat(),
            }
            for r in regs
        ],
    }
