"""MechPulse AI - backend application entry point.

Foundation only: creates the FastAPI application instance.
No API routes are registered yet (added in later tasks).

Run (from the backend/ folder):
    uvicorn app.main:app --reload
"""
from fastapi import FastAPI

app = FastAPI(
    title="MechPulse AI",
    description="Intelligent Predictive Maintenance & Industrial Intelligence Platform",
    version="0.1.0",
)
