"""In-app notification evaluation, duplicate prevention, and optional SMTP dispatch."""

from __future__ import annotations

from datetime import date, timedelta
from email.message import EmailMessage
import smtplib
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.config import get_settings
from app.core.logger import get_logger
from app.core.security import utcnow
from app.models.auth import User
from app.models.workspace import Alert, Notification

logger = get_logger("agrimandi.notifications")


class NotificationService:
    """Evaluate user alerts against latest market analytics without sending duplicate alerts."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.vol_analyzer = VolatilityAnalyzer()

    def create_notification(
        self,
        db: Session,
        user_id: int,
        title: str,
        message: str,
        category: str = "info",
        alert_id: Optional[int] = None,
        dedup_key: Optional[str] = None,
    ) -> Optional[Notification]:
        """Create an in-app notification if dedup_key was not already recorded recently."""
        if dedup_key:
            exists = (
                db.query(Notification)
                .filter(Notification.user_id == user_id, Notification.dedup_key == dedup_key)
                .first()
            )
            if exists:
                return None

        notif = Notification(
            user_id=user_id,
            alert_id=alert_id,
            title=title[:140],
            message=message,
            category=category,
            is_read=False,
            dedup_key=dedup_key,
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)

        # Optional SMTP dispatch when configured
        if self.settings.SMTP_HOST and self.settings.SMTP_FROM:
            user = db.query(User).filter(User.id == user_id).first()
            if user and user.email:
                self._try_send_email(user.email, title, message)
        return notif

    def _try_send_email(self, recipient: str, subject: str, body: str) -> None:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[AgriMandi Intelligence] {subject}"
            msg["From"] = self.settings.SMTP_FROM
            msg["To"] = recipient
            msg.set_content(body)
            with smtplib.SMTP(self.settings.SMTP_HOST, self.settings.SMTP_PORT, timeout=8) as server:
                if self.settings.SMTP_USE_TLS:
                    server.starttls()
                if self.settings.SMTP_USERNAME and self.settings.SMTP_PASSWORD:
                    server.login(self.settings.SMTP_USERNAME, self.settings.SMTP_PASSWORD)
                server.send_message(msg)
        except Exception as exc:
            logger.warning("SMTP dispatch skipped/failed: %s", exc)

    def evaluate_alerts(self, db: Session, df: pd.DataFrame) -> int:
        """Evaluate all active alerts against latest dataset slice and emit deduplicated notifications."""
        if df.empty:
            return 0
        alerts = db.query(Alert).filter(Alert.is_active.is_(True)).all()
        if not alerts:
            return 0

        work = df.copy()
        work["reporting_date"] = pd.to_datetime(work["reporting_date"]).dt.date
        latest_date = work["reporting_date"].max()
        created_count = 0

        for alert in alerts:
            sub = work[work["commodity_name"] == alert.commodity_name]
            if alert.market_name:
                sub = sub[sub["market_name"] == alert.market_name]
            if sub.empty:
                continue

            sub_sorted = sub.sort_values("reporting_date", ascending=False)
            latest_row = sub_sorted.iloc[0]
            latest_price = float(latest_row["modal_price"])
            rep_d = str(latest_row["reporting_date"])
            mkt_label = alert.market_name or str(latest_row["market_name"])
            dedup = f"alert:{alert.id}:{rep_d}:{alert.alert_type}"

            triggered = False
            title = ""
            message = ""
            cat = "info"

            if alert.alert_type == "price_above" and latest_price >= alert.threshold_value:
                triggered = True
                cat = "success"
                title = f"{alert.commodity_name} reached ₹{latest_price:,.0f}/qtl"
                message = (
                    f"{alert.commodity_name} at {mkt_label} reached ₹{latest_price:,.2f}/qtl "
                    f"on {rep_d} (threshold ≥ ₹{alert.threshold_value:,.2f})."
                )
            elif alert.alert_type == "price_below" and latest_price <= alert.threshold_value:
                triggered = True
                cat = "warning"
                title = f"{alert.commodity_name} dropped to ₹{latest_price:,.0f}/qtl"
                message = (
                    f"{alert.commodity_name} at {mkt_label} fell to ₹{latest_price:,.2f}/qtl "
                    f"on {rep_d} (threshold ≤ ₹{alert.threshold_value:,.2f})."
                )
            elif alert.alert_type == "volatility_pct":
                vres = self.vol_analyzer.analyze_series(sub, window=7)
                if vres.get("available") and (vres["latest_volatility_pct"] or 0.0) >= alert.threshold_value:
                    triggered = True
                    cat = "warning"
                    vol_val = vres["latest_volatility_pct"]
                    title = f"High Volatility: {alert.commodity_name} ({vol_val:.1f}%)"
                    message = (
                        f"7-day rolling volatility for {alert.commodity_name} at {mkt_label} "
                        f"is {vol_val:.2f}% (above {alert.threshold_value:.1f}% threshold)."
                    )
            elif alert.alert_type == "arbitrage_pct":
                comm_latest = (
                    work[work["commodity_name"] == alert.commodity_name]
                    .sort_values("reporting_date", ascending=False)
                    .groupby("market_name", as_index=False)
                    .first()
                )
                if len(comm_latest) >= 2:
                    min_p = float(comm_latest["modal_price"].min())
                    max_p = float(comm_latest["modal_price"].max())
                    est_margin = ((max_p - min_p - 250.0) / min_p) * 100.0 if min_p > 0 else 0.0
                    if est_margin >= alert.threshold_value:
                        triggered = True
                        cat = "success"
                        title = f"Arbitrage Alert: {alert.commodity_name} ({est_margin:.1f}%)"
                        message = (
                            f"Indicative inter-mandi spread for {alert.commodity_name} reached "
                            f"{est_margin:.2f}% (assuming ₹250/qtl benchmark freight)."
                        )

            if triggered:
                notif = self.create_notification(
                    db=db,
                    user_id=alert.user_id,
                    title=title,
                    message=message,
                    category=cat,
                    alert_id=alert.id,
                    dedup_key=dedup,
                )
                if notif:
                    alert.last_triggered_at = utcnow()
                    alert.last_trigger_signature = dedup
                    db.commit()
                    created_count += 1

        return created_count
