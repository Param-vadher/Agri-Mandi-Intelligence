"""Jinja2 HTML page routes with backend authentication, RBAC enforcement, and i18n locales."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.permissions import get_optional_user
from app.core.security import is_safe_redirect_url
from app.database import get_db
from app.models.auth import User
from app.models.market import (
    Commodity,
    CommodityCategory,
    CommodityVariety,
    Mandi,
    State,
    TransportRate,
)
from app.models.operations import DataSource, IngestionBatch, RejectedRecord
from app.preprocessing.regex_cleaner import AgriRegexCleaner
from app.storage.mandi_history_store import MandiHistoryStore

router = APIRouter(tags=["Pages"])
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"


class _CompatTemplates(Jinja2Templates):
    def TemplateResponse(self, name_or_request, context_or_name=None, context=None, **kwargs):  # type: ignore[override]
        if isinstance(name_or_request, str):
            ctx = context_or_name or {}
            req = ctx.get("request")
            return super().TemplateResponse(request=req, name=name_or_request, context=ctx, **kwargs)
        return super().TemplateResponse(name_or_request, context_or_name, context=context, **kwargs)


templates = _CompatTemplates(directory=str(TEMPLATES_DIR))


@lru_cache
def _load_locale_raw(lang: str) -> Dict[str, Any]:
    path = LOCALES_DIR / f"{lang}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def get_translations(lang: str) -> Dict[str, Any]:
    """Return locale dictionary with English fallback for any missing keys."""
    en = _load_locale_raw("en")
    if lang not in ("hi", "gu"):
        return en
    target = _load_locale_raw(lang)
    merged: Dict[str, Any] = {}
    for section, vals in en.items():
        if isinstance(vals, dict):
            merged[section] = {**vals, **(target.get(section) or {})}
        else:
            merged[section] = target.get(section, vals)
    return merged


def _resolve_lang(request: Request, user: Optional[User]) -> str:
    cookie_lang = request.cookies.get("agrimandi_lang")
    if cookie_lang in ("en", "hi", "gu"):
        return cookie_lang
    if user and user.preferred_language in ("en", "hi", "gu"):
        return user.preferred_language
    return "en"


def _base_context(
    request: Request,
    db: Session,
    user: Optional[User],
    active_page: str,
    page_title: str,
) -> Dict[str, Any]:
    settings = get_settings()
    lang = _resolve_lang(request, user)
    latest_batch = db.query(IngestionBatch).order_by(IngestionBatch.created_at.desc()).first()
    return {
        "request": request,
        "user": user,
        "user_theme": user.preferred_theme if user else "light",
        "lang": lang,
        "t": get_translations(lang),
        "active_page": active_page,
        "page_title": page_title,
        "demo_mode": settings.DEMO_MODE,
        "last_sync": latest_batch.created_at.strftime("%Y-%m-%d %H:%M UTC") if latest_batch else None,
    }


def _require_page_user(request: Request, user: Optional[User]) -> Optional[RedirectResponse]:
    if not user:
        nxt = quote(str(request.url.path), safe="/")
        return RedirectResponse(url=f"/login?next={nxt}", status_code=status.HTTP_302_FOUND)
    return None


@router.get("/", response_class=HTMLResponse)
def landing_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    settings = get_settings()
    dm = "demo" if settings.DEMO_MODE else "real"
    store = MandiHistoryStore()
    summary = store.get_summary_stats(data_mode=dm)
    df = store.query_prices(
        data_mode=dm,
        columns=["reporting_date", "commodity_name", "market_name", "modal_price"],
    )

    ticker_items = []
    hero_series = {"dates": [], "prices": []}
    comparison_preview = {"markets": [], "prices": []}
    if not df.empty:
        latest_per_comm = df.sort_values("reporting_date", ascending=False).groupby("commodity_name", as_index=False).first()
        ticker_items = [
            {
                "commodity": r["commodity_name"],
                "market": r["market_name"],
                "modal_price": float(r["modal_price"]),
                "date": str(r["reporting_date"]),
            }
            for _, r in latest_per_comm.head(10).iterrows()
        ]
        onion_df = df[df["commodity_name"] == "Onion"].sort_values("reporting_date")
        if not onion_df.empty:
            daily_onion = onion_df.groupby("reporting_date", as_index=False)["modal_price"].mean().tail(45)
            hero_series = {
                "dates": [str(d) for d in daily_onion["reporting_date"].tolist()],
                "prices": [round(float(p), 2) for p in daily_onion["modal_price"].tolist()],
            }
            latest_onion_mkts = onion_df.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first().head(8)
            comparison_preview = {
                "markets": latest_onion_mkts["market_name"].tolist(),
                "prices": [round(float(p), 2) for p in latest_onion_mkts["modal_price"].tolist()],
            }

    categories = db.query(CommodityCategory).all()
    ctx = _base_context(request, db, user, "home", "Home")
    ctx.update(
        {
            "summary": summary,
            "ticker_items": ticker_items,
            "hero_series": hero_series,
            "comparison_preview": comparison_preview,
            "categories": categories,
        }
    )
    return templates.TemplateResponse("index.html", ctx)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    next: Optional[str] = "/dashboard",
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    if user:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    safe_next = next if is_safe_redirect_url(next) else "/dashboard"
    ctx = _base_context(request, db, None, "login", "Login")
    ctx["next_url"] = safe_next
    return templates.TemplateResponse("auth/login.html", ctx)


@router.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    if user:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("auth/register.html", _base_context(request, db, None, "register", "Register"))


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        "auth/forgot_password.html", _base_context(request, db, None, "forgot", "Forgot Password")
    )


@router.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(request: Request, token: str = "", db: Session = Depends(get_db)):
    ctx = _base_context(request, db, None, "reset", "Reset Password")
    ctx["token"] = token
    return templates.TemplateResponse("auth/reset_password.html", ctx)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "dashboard", "Dashboard")
    ctx["commodities"] = db.query(Commodity).filter(Commodity.is_active.is_(True)).order_by(Commodity.name).all()
    return templates.TemplateResponse("dashboard/index.html", ctx)


@router.get("/prices", response_class=HTMLResponse)
def prices_page(
    request: Request,
    search: str = "",
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "prices", "Mandi Prices")
    ctx["initial_search"] = search
    ctx["commodities"] = db.query(Commodity).filter(Commodity.is_active.is_(True)).order_by(Commodity.name).all()
    ctx["states"] = db.query(State).order_by(State.name).all()
    return templates.TemplateResponse("dashboard/prices.html", ctx)


@router.get("/commodities", response_class=HTMLResponse)
def commodities_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "commodities", "Commodities")
    ctx["categories"] = db.query(CommodityCategory).order_by(CommodityCategory.name).all()
    return templates.TemplateResponse("commodities/index.html", ctx)


@router.get("/commodities/{name}", response_class=HTMLResponse)
def commodity_detail_page(
    name: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    comm = db.query(Commodity).filter(Commodity.name == name).first()
    if not comm:
        raise HTTPException(status_code=404, detail="Commodity not found.")
    varieties = [v.name for v in db.query(CommodityVariety).filter(CommodityVariety.commodity_id == comm.id).all()]
    ctx = _base_context(request, db, user, "commodities", comm.name)
    ctx["commodity"] = comm
    ctx["varieties"] = varieties
    return templates.TemplateResponse("commodities/detail.html", ctx)


@router.get("/markets", response_class=HTMLResponse)
def markets_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "markets", "Market Directory")
    ctx["states"] = db.query(State).order_by(State.name).all()
    return templates.TemplateResponse("markets/index.html", ctx)


@router.get("/markets/{market_code}", response_class=HTMLResponse)
def market_detail_page(
    market_code: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    mandi = db.query(Mandi).filter(Mandi.market_code == market_code).first()
    if not mandi:
        raise HTTPException(status_code=404, detail="Mandi market not found.")
    df = MandiHistoryStore().query_prices(data_mode="demo", market_name=mandi.name, columns=["commodity_name"])
    supported = sorted(df["commodity_name"].unique().tolist()) if not df.empty else ["Onion"]
    ctx = _base_context(request, db, user, "markets", mandi.name)
    ctx["mandi"] = mandi
    ctx["supported_commodities"] = supported
    return templates.TemplateResponse("markets/detail.html", ctx)


@router.get("/compare", response_class=HTMLResponse)
def compare_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "compare", "Compare Markets")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("analytics/compare.html", ctx)


@router.get("/transport", response_class=HTMLResponse)
def transport_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "transport", "Transportation Calculator")
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    ctx["vehicles"] = db.query(TransportRate).order_by(TransportRate.capacity_quintals).all()
    return templates.TemplateResponse("analytics/transport.html", ctx)


@router.get("/arbitrage", response_class=HTMLResponse)
def arbitrage_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "arbitrage", "Arbitrage Analyzer")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    return templates.TemplateResponse("analytics/arbitrage.html", ctx)


@router.get("/arbitrage-matrix", response_class=HTMLResponse)
def arbitrage_matrix_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    if not (user.has_role("trader") or user.has_role("admin")):
        raise HTTPException(status_code=403, detail="Arbitrage Matrix requires Trader or Administrator role.")
    ctx = _base_context(request, db, user, "matrix", "Arbitrage Matrix")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    return templates.TemplateResponse("analytics/matrix.html", ctx)


@router.get("/volatility", response_class=HTMLResponse)
def volatility_page(
    request: Request,
    commodity: str = "Onion",
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "volatility", "Price Volatility")
    ctx["initial_commodity"] = commodity
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("analytics/volatility.html", ctx)


@router.get("/arrivals", response_class=HTMLResponse)
def arrivals_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "arrivals", "Arrival Analysis")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("analytics/arrivals.html", ctx)


@router.get("/seasonality", response_class=HTMLResponse)
def seasonality_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "seasonality", "Seasonal Analysis")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    return templates.TemplateResponse("analytics/seasonality.html", ctx)


@router.get("/forecast", response_class=HTMLResponse)
def forecast_page(
    request: Request,
    commodity: str = "Onion",
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "forecast", "Price Forecast")
    ctx["initial_commodity"] = commodity
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("forecasting/index.html", ctx)


@router.get("/recommendations", response_class=HTMLResponse)
def recommendations_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "recommendations", "Market Recommendations")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("analytics/recommendations.html", ctx)


@router.get("/map", response_class=HTMLResponse)
def map_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    mandis = db.query(Mandi).order_by(Mandi.name).all()
    mandis_json = [
        {
            "id": m.id,
            "market_code": m.market_code,
            "name": m.name,
            "state": m.state.name if m.state else "",
            "district": m.district.name if m.district else "",
            "latitude": m.latitude,
            "longitude": m.longitude,
            "coordinates_verified": m.coordinates_verified,
        }
        for m in mandis
    ]
    ctx = _base_context(request, db, user, "map", "Mandi Map")
    ctx["mandis"] = mandis
    ctx["mandis_json"] = mandis_json
    ctx["states"] = db.query(State).order_by(State.name).all()
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    return templates.TemplateResponse("markets/map.html", ctx)


@router.get("/watchlist", response_class=HTMLResponse)
def watchlist_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "watchlist", "Watchlist")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("dashboard/watchlist.html", ctx)


@router.get("/alerts", response_class=HTMLResponse)
def alerts_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "alerts", "Alerts")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    return templates.TemplateResponse("dashboard/alerts.html", ctx)


@router.get("/notifications", response_class=HTMLResponse)
def notifications_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        "dashboard/notifications.html", _base_context(request, db, user, "notifications", "Notifications")
    )


@router.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "reports", "Reports")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["states"] = db.query(State).order_by(State.name).all()
    return templates.TemplateResponse("reports/index.html", ctx)


@router.get("/evaluation", response_class=HTMLResponse)
def evaluation_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    import pandas as pd

    settings = get_settings()
    scen_path = settings.sample_dir / "arbitrage_scenarios.csv"
    scenarios = pd.read_csv(scen_path).to_dict(orient="records") if scen_path.exists() else []
    ctx = _base_context(request, db, user, "evaluation", "Evaluation Metrics")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["scenarios"] = scenarios
    return templates.TemplateResponse("analytics/evaluation.html", ctx)


@router.get("/data-sources", response_class=HTMLResponse)
def data_sources_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    if not user.has_role("admin"):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    ctx = _base_context(request, db, user, "sources", "Data Sources")
    ctx["sources"] = db.query(DataSource).all()
    ctx["batches"] = db.query(IngestionBatch).order_by(IngestionBatch.created_at.desc()).limit(15).all()
    return templates.TemplateResponse("analytics/data_sources.html", ctx)


@router.get("/data-quality", response_class=HTMLResponse)
def data_quality_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    if not user.has_role("admin"):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    settings = get_settings()
    raw_json = settings.sample_dir / "raw_mandi_prices.json"
    names = []
    if raw_json.exists():
        names = [str(r.get("commodity_name", "")) for r in json.loads(raw_json.read_text(encoding="utf-8"))]
    std_rate = AgriRegexCleaner().compute_standardization_rate(names)
    summary = MandiHistoryStore().get_summary_stats(data_mode="demo" if settings.DEMO_MODE else "real")
    ctx = _base_context(request, db, user, "quality", "Data Quality")
    ctx["std_rate"] = std_rate
    ctx["summary"] = summary
    ctx["rejected"] = db.query(RejectedRecord).order_by(RejectedRecord.created_at.desc()).limit(25).all()
    return templates.TemplateResponse("analytics/data_quality.html", ctx)


@router.get("/methodology", response_class=HTMLResponse)
def methodology_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        "analytics/methodology.html", _base_context(request, db, user, "methodology", "Methodology")
    )


@router.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    ctx = _base_context(request, db, user, "profile", "Profile")
    ctx["states"] = db.query(State).order_by(State.name).all()
    return templates.TemplateResponse("auth/profile.html", ctx)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    return templates.TemplateResponse("auth/settings.html", _base_context(request, db, user, "settings", "Settings"))


@router.get("/change-password", response_class=HTMLResponse)
def change_password_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        "auth/change_password.html", _base_context(request, db, user, "profile", "Change Password")
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    redir = _require_page_user(request, user)
    if redir:
        return redir
    if not user.has_role("admin"):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    ctx = _base_context(request, db, user, "admin", "Administrator Panel")
    ctx["commodities"] = db.query(Commodity).order_by(Commodity.name).all()
    ctx["mandis"] = db.query(Mandi).order_by(Mandi.name).all()
    ctx["categories"] = db.query(CommodityCategory).order_by(CommodityCategory.name).all()
    ctx["states"] = db.query(State).order_by(State.name).all()
    return templates.TemplateResponse("admin/index.html", ctx)
