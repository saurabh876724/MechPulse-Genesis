"""MechPulse AI - FastAPI application entry point.

Run (from the backend/ folder, single worker required - in-process state):
    uvicorn app.main:app --workers 1
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.services.model_registry import load_registry
from app.services.simulator_runner import SimulatorRunner
from app.services.telemetry_repository import InMemoryTelemetryRepository
from app.simulator.registry import create_default_registry
from app.simulator.schemas import SimulationConfig
from app.simulator.simulator import SimulationEngine


def _load_models(settings: Settings, state):
    state.model_registry = load_registry(settings.model_dir, settings.failure_model_name)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    logger = configure_logging()
    app.state.settings = settings
    app.state.model_registry = None
    try:
        _load_models(settings, app.state)
    except Exception as error:
        logger.error("model_load_failed: %s", error)
    engine = SimulationEngine(
        create_default_registry(seed=settings.simulator_seed),
        SimulationConfig(interval_seconds=settings.simulator_interval_seconds),
    )
    app.state.simulator_engine = engine
    app.state.telemetry = InMemoryTelemetryRepository(settings.telemetry_buffer_size)
    app.state.alert_status = {}
    app.state.simulator_runner = SimulatorRunner(
        engine,
        app.state.telemetry,
        app.state.model_registry,
        interval_seconds=settings.simulator_interval_seconds,
    )
    try:
        yield
    finally:
        await app.state.simulator_runner.shutdown()
        logger.info("shutdown_complete")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    application = FastAPI(
        title=resolved.app_name,
        description="Intelligent Predictive Maintenance & Industrial Intelligence Platform",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["X-API-Key", "X-Request-ID", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    register_exception_handlers(application)
    application.include_router(api_router, prefix=resolved.api_v1_prefix)
    return application


app = create_app()

__all__ = ["app", "create_app"]
