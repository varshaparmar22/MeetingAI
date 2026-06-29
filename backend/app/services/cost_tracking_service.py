"""
Cost Tracking Service - Monitor API Usage
Tracks Whisper, Claude API costs per customer/workspace
Alerts on budget overruns
"""

import logging
from typing import Dict, Optional
from datetime import datetime, timedelta
from sqlalchemy import func

from app.infrastructure.models import APICost

logger = logging.getLogger(__name__)


class CostTrackingService:
    """
    Tracks API costs for billing, monitoring, and optimization.

    Features:
    - Per-service cost tracking (Whisper, Claude, S3)
    - Budget alerts
    - Cost trends
    - Customer billing integration
    """

    # Monthly budget limits (can be overridden per workspace)
    DEFAULT_MONTHLY_BUDGET = 1000.0  # $1000/month default

    def __init__(self, db):
        self.db = db

    def log_cost(
        self,
        workspace_id: str,
        service: str,
        operation: str,
        cost: float,
        quantity: Optional[float] = None,
        metadata: Optional[str] = None,
    ) -> bool:
        """
        Log an API cost.

        Args:
            workspace_id: Workspace UUID
            service: "whisper", "claude", "s3"
            operation: "transcribe", "summarize", etc
            cost: Cost in USD
            quantity: Amount used (minutes, tokens, GB)
            metadata: Additional info

        Returns:
            True if logged successfully
        """
        try:
            log_entry = APICost(
                workspace_id=workspace_id,
                service=service,
                operation=operation,
                cost=cost,
                quantity=quantity,
                cost_metadata=metadata,
            )

            self.db.add(log_entry)
            self.db.commit()

            logger.info(
                f"Cost logged: {service}/{operation} = ${cost} (qty: {quantity})"
            )
            return True

        except Exception as e:
            logger.error(f"Cost logging failed: {str(e)}")
            self.db.rollback()
            return False

    def get_monthly_cost(
        self,
        workspace_id: str,
        month: Optional[datetime] = None,
    ) -> Dict[str, float]:
        """
        Get total cost for workspace in given month.

        Args:
            workspace_id: Workspace UUID
            month: Month to query (default: current month)

        Returns:
            {
                "whisper": 288.00,
                "claude": 16.00,
                "s3": 75.00,
                "total": 379.00
            }
        """
        try:
            if not month:
                month = datetime.utcnow()

            # Get first and last day of month
            first_day = month.replace(day=1)
            if month.month == 12:
                last_day = first_day.replace(year=month.year + 1, month=1) - timedelta(
                    days=1
                )
            else:
                last_day = first_day.replace(month=month.month + 1) - timedelta(days=1)

            # Query costs for the month
            costs_by_service = (
                self.db.query(APICost.service, func.sum(APICost.cost))
                .filter(
                    APICost.workspace_id == workspace_id,
                    APICost.created_at >= first_day,
                    APICost.created_at <= last_day,
                )
                .group_by(APICost.service)
                .all()
            )

            result = {}
            total = 0.0

            for service, cost in costs_by_service:
                result[service] = round(cost, 2)
                total += cost

            result["total"] = round(total, 2)
            result["month"] = month.strftime("%B %Y")

            return result

        except Exception as e:
            logger.error(f"Monthly cost query failed: {str(e)}")
            return {"error": str(e)}

    def get_daily_trend(
        self,
        workspace_id: str,
        days: int = 30,
    ) -> Dict:
        """
        Get daily cost trend for the last N days.

        Returns:
            {
                "days": [
                    {"date": "2026-06-20", "cost": 12.50},
                    ...
                ],
                "avg_daily": 9.87,
                "trend": "increasing"
            }
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            daily_costs = (
                self.db.query(
                    func.date(APICost.created_at).label("date"),
                    func.sum(APICost.cost).label("cost"),
                )
                .filter(
                    APICost.workspace_id == workspace_id,
                    APICost.created_at >= cutoff_date,
                )
                .group_by(func.date(APICost.created_at))
                .order_by(func.date(APICost.created_at))
                .all()
            )

            days_data = [
                {"date": str(date), "cost": round(cost, 2)} for date, cost in daily_costs
            ]

            avg_daily = sum(d["cost"] for d in days_data) / len(days_data) if days_data else 0

            # Simple trend: increasing if last week > first week
            if len(days_data) > 7:
                first_week = sum(d["cost"] for d in days_data[:7]) / 7
                last_week = sum(d["cost"] for d in days_data[-7:]) / 7
                trend = "increasing" if last_week > first_week else "stable"
            else:
                trend = "insufficient_data"

            return {
                "days": days_data,
                "avg_daily": round(avg_daily, 2),
                "trend": trend,
                "period_days": days,
            }

        except Exception as e:
            logger.error(f"Trend query failed: {str(e)}")
            return {"error": str(e)}

    def check_budget_alert(
        self,
        workspace_id: str,
        budget_limit: Optional[float] = None,
    ) -> Dict:
        """
        Check if workspace is approaching budget limit.

        Args:
            workspace_id: Workspace UUID
            budget_limit: Monthly budget (default: DEFAULT_MONTHLY_BUDGET)

        Returns:
            {
                "current_month_cost": 599.50,
                "budget": 1000.00,
                "percentage": 59.95,
                "alert": False,
                "message": "Cost at 59.95% of budget"
            }
        """
        try:
            budget = budget_limit or self.DEFAULT_MONTHLY_BUDGET

            monthly_cost = self.get_monthly_cost(workspace_id)
            current_cost = monthly_cost.get("total", 0.0)

            percentage = (current_cost / budget) * 100 if budget > 0 else 0

            # Alert thresholds
            alert = False
            severity = "info"
            message = f"Cost at {percentage:.1f}% of budget"

            if percentage >= 100:
                alert = True
                severity = "critical"
                message = "🚨 BUDGET EXCEEDED"
            elif percentage >= 90:
                alert = True
                severity = "warning"
                message = "⚠️ Approaching budget limit (90%+)"
            elif percentage >= 75:
                alert = True
                severity = "info"
                message = "📊 Cost at 75%+ of budget"

            return {
                "current_month_cost": round(current_cost, 2),
                "budget": budget,
                "percentage": round(percentage, 2),
                "alert": alert,
                "severity": severity,
                "message": message,
            }

        except Exception as e:
            logger.error(f"Budget check failed: {str(e)}")
            return {"error": str(e)}

    def get_cost_by_service(
        self,
        workspace_id: str,
        days: int = 30,
    ) -> Dict:
        """
        Break down costs by service.

        Returns:
            {
                "whisper": {"total": 288.00, "operations": 100, "avg_per_op": 2.88},
                "claude": {"total": 16.00, "operations": 50, "avg_per_op": 0.32},
                ...
            }
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            # Get costs by service
            service_costs = (
                self.db.query(
                    APICost.service,
                    func.sum(APICost.cost).label("total"),
                    func.count(APICost.id).label("count"),
                )
                .filter(
                    APICost.workspace_id == workspace_id,
                    APICost.created_at >= cutoff_date,
                )
                .group_by(APICost.service)
                .all()
            )

            result = {}
            for service, total, count in service_costs:
                result[service] = {
                    "total": round(total, 2),
                    "operations": count,
                    "avg_per_operation": round(total / count, 4) if count > 0 else 0,
                }

            return result

        except Exception as e:
            logger.error(f"Service breakdown failed: {str(e)}")
            return {"error": str(e)}
