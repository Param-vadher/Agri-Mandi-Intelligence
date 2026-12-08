"""User workspace APIs: Watchlist, Alerts, Notifications, and public Contact submission."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.permissions import get_current_user, verify_csrf
from app.core.rate_limiter import rate_limiter
from app.database import get_db
from app.models.auth import User
from app.models.workspace import Alert, ContactMessage, Notification, Watchlist, WatchlistItem

router = APIRouter(prefix="/api/v1", tags=["Workspace"])


class WatchlistItemCreate(BaseModel):
    commodity_name: str = Field(min_length=1, max_length=100)
    market_name: Optional[str] = Field(default=None, max_length=120)
    state_name: Optional[str] = Field(default=None, max_length=80)
    variety: Optional[str] = Field(default=None, max_length=80)
    grade: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=255)


class AlertCreate(BaseModel):
    alert_type: Literal["price_above", "price_below", "arbitrage_pct", "volatility_pct"]
    commodity_name: str = Field(min_length=1, max_length=100)
    market_name: Optional[str] = Field(default=None, max_length=120)
    threshold_value: float = Field(gt=0)


class ContactSubmit(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    subject: str = Field(min_length=3, max_length=150)
    message: str = Field(min_length=10, max_length=2000)


def _get_or_create_watchlist(db: Session, user: User) -> Watchlist:
    wl = db.query(Watchlist).filter(Watchlist.user_id == user.id).first()
    if not wl:
        wl = Watchlist(user_id=user.id, name="My AgriMandi Watchlist")
        db.add(wl)
        db.commit()
        db.refresh(wl)
    return wl


@router.get("/watchlist")
def get_watchlist(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wl = _get_or_create_watchlist(db, current_user)
    return {
        "watchlist_id": wl.id,
        "name": wl.name,
        "items": [
            {
                "id": it.id,
                "commodity_name": it.commodity_name,
                "market_name": it.market_name,
                "state_name": it.state_name,
                "variety": it.variety,
                "grade": it.grade,
                "notes": it.notes,
                "created_at": it.created_at.isoformat(),
            }
            for it in wl.items
        ],
    }


@router.post("/watchlist", status_code=status.HTTP_201_CREATED)
def add_watchlist_item(
    payload: WatchlistItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    wl = _get_or_create_watchlist(db, current_user)
    item = WatchlistItem(
        watchlist_id=wl.id,
        commodity_name=payload.commodity_name.strip(),
        market_name=payload.market_name.strip() if payload.market_name else None,
        state_name=payload.state_name.strip() if payload.state_name else None,
        variety=payload.variety.strip() if payload.variety else None,
        grade=payload.grade.strip() if payload.grade else None,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "commodity_name": item.commodity_name, "market_name": item.market_name}


@router.delete("/watchlist/{item_id}")
def delete_watchlist_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    item = (
        db.query(WatchlistItem)
        .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
        .filter(WatchlistItem.id == item_id, Watchlist.user_id == current_user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")
    db.delete(item)
    db.commit()
    return {"message": "Removed from watchlist."}


@router.get("/alerts")
def list_alerts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Alert).filter(Alert.user_id == current_user.id).order_by(Alert.created_at.desc()).all()
    return {
        "items": [
            {
                "id": a.id,
                "alert_type": a.alert_type,
                "commodity_name": a.commodity_name,
                "market_name": a.market_name,
                "threshold_value": a.threshold_value,
                "is_active": a.is_active,
                "last_triggered_at": a.last_triggered_at.isoformat() if a.last_triggered_at else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post("/alerts", status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    alert = Alert(
        user_id=current_user.id,
        alert_type=payload.alert_type,
        commodity_name=payload.commodity_name.strip(),
        market_name=payload.market_name.strip() if payload.market_name else None,
        threshold_value=payload.threshold_value,
        is_active=True,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return {"id": alert.id, "alert_type": alert.alert_type, "commodity_name": alert.commodity_name}


@router.delete("/alerts/{alert_id}")
def delete_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.user_id == current_user.id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    db.delete(alert)
    db.commit()
    return {"message": "Alert deleted."}


@router.get("/notifications")
def list_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    unread = sum(1 for r in rows if not r.is_read)
    return {
        "unread_count": unread,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ],
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).update(
        {"is_read": True}
    )
    db.commit()
    return {"message": "All notifications marked as read."}


@router.post("/contact", status_code=status.HTTP_201_CREATED)
def submit_contact_message(
    payload: ContactSubmit,
    request: Request,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry = rate_limiter.check_and_record(f"contact:{client_ip}", max_attempts=5, window_seconds=300)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many messages. Retry in {retry}s.")
    msg = ContactMessage(
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        subject=payload.subject.strip(),
        message=payload.message.strip(),
    )
    db.add(msg)
    db.commit()
    return {"message": "Thank you! Your inquiry has been recorded."}
