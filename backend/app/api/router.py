"""Versioned /api/v1 router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from .routes import alerts, anomalies, assistant, health, machines, maintenance, predictions, recommendations, reports, simulator

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(machines.router)
api_router.include_router(simulator.router)
api_router.include_router(predictions.router)
api_router.include_router(anomalies.router)
api_router.include_router(alerts.router)
api_router.include_router(maintenance.router)
api_router.include_router(recommendations.router)
api_router.include_router(reports.router)
api_router.include_router(assistant.router)
