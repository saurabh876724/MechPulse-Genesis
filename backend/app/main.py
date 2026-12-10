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
from app.database.repository import DatabaseTelemetryRepository
from app.database.session import DatabaseManager
from app.services.model_registry import load_registry
from app.services.simulator_runner import SimulatorRunner
from app.simulator.registry import create_default_registry
from app.simulator.schemas import SimulationConfig
from app.simulator.simulator import SimulationEngine


def _load_models(settings: Settings, state):
    state.model_registry = load_registry(settings.model_dir, settings.failure_model_name)


def _machine_seed(engine: SimulationEngine) -> list[dict]:
    return [
        {
            "machine_id": machine.machine_id,
            "equipment_type": machine.equipment_type,
            "product_type": machine.product_type,
            "operating_condition": machine.operating_condition.value,
            "status": machine.status.value,
        }
        for machine in engine.registry.list_machines()
    ]


def _model_seed(registry) -> list[dict]:
    entries = []
    if registry is not None:
        bundle = registry.failure_bundle
        entries.append(
            {
                "model_name": bundle.model_name,
                "model_version": bundle.model_version,
                "model_kind": "FAILURE_PREDICTION",
                "target": bundle.metadata.target,
                "feature_names": list(bundle.metadata.feature_names),
                "positive_class_label": bundle.metadata.positive_class_label,
                "decision_threshold": bundle.decision_threshold,
                "artifact_sha256": bundle.metadata.artifact_sha256,
                "is_active": True,
            }
        )
        anomaly_bundle = registry.sentinel.detector.bundle
        entries.append(
            {
                "model_name": "isolation_forest",
                "model_version": anomaly_bundle.metadata.model_version,
                "model_kind": "ANOMALY_DETECTION",
                "target": None,
                "feature_names": list(anomaly_bundle.metadata.input_feature_names),
                "positive_class_label": None,
                "decision_threshold": None,
                "artifact_sha256": anomaly_bundle.metadata.artifact_sha256,
                "is_active": True,
            }
        )
    return entries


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
    app.state.database = DatabaseManager(
        settings.database_url,
        echo=settings.database_echo,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_recycle_seconds=settings.database_pool_recycle_seconds,
    )
    app.state.telemetry = DatabaseTelemetryRepository(
        app.state.database.session_factory,
        failure_model_name=settings.failure_model_name,
    )
    if app.state.telemetry.check_connectivity():
        try:
            app.state.telemetry.seed_reference_data(_machine_seed(engine), _model_seed(app.state.model_registry))
        except Exception as error:
            logger.error("database_seed_failed (run 'alembic upgrade head'): %s", error)
    else:
        logger.error("database_unreachable: %s", settings.database_url)
    app.state.alert_status = {}
    try:
        from app.rag.services import build_rag_services

        app.state.rag = build_rag_services(settings, app.state.database.session_factory)
    except Exception as error:
        app.state.rag = None
        logger.error("rag_init_failed: %s", error)
    try:
        from app.maintenance.evidence import EvidenceCollector
        from app.maintenance.explanation import RecommendationExplainer
        from app.maintenance.recommendation_service import RecommendationService

        explainer = None
        if app.state.rag is not None:
            explainer = RecommendationExplainer(app.state.rag.provider)
        app.state.recommendations = RecommendationService(
            app.state.database.session_factory,
            EvidenceCollector(
                app.state.telemetry,
                engine.registry.list_machines(),
                assistant=app.state.rag.assistant if app.state.rag is not None else None,
            ),
            explainer=explainer,
        )
    except Exception as error:
        app.state.recommendations = None
        logger.error("recommendation_engine_init_failed: %s", error)
    try:
        from app.reporting import ReportDataCollector, ReportService

        app.state.reports = ReportService(
            app.state.database.session_factory,
            ReportDataCollector(
                app.state.telemetry,
                engine.registry.list_machines(),
                recommendations=app.state.recommendations,
            ),
            settings.reports_dir,
        )
    except Exception as error:
        app.state.reports = None
        logger.error("reporting_init_failed: %s", error)
    app.state.simulator_runner = SimulatorRunner(
        engine,
        app.state.telemetry,
        app.state.model_registry,
        interval_seconds=settings.simulator_interval_seconds,
        seed=settings.simulator_seed,
    )
    try:
        yield
    finally:
        await app.state.simulator_runner.shutdown()
        app.state.database.dispose()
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
