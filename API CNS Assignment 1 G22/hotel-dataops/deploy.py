"""
1.5 DataOps - schedule the hotel cancellation pipeline to run every 2 minutes.

Prerequisite (Prefect Cloud, free tier is enough):
    prefect cloud login            # paste your API key, choose the workspace

Then run:
    python deploy.py

This registers the deployment 'hotel-every-2-min' in Prefect Cloud with an
interval schedule of 120 seconds and keeps a process alive that executes the
scheduled runs. Leave the terminal open; every run, its task states and all
log lines appear on the Prefect Cloud dashboard (Runs, Deployments, Artifacts).
Press Ctrl+C to stop.
"""

from datetime import timedelta

from pipeline.hotel_pipeline import hotel_pipeline

if __name__ == "__main__":
    hotel_pipeline.serve(
        name="hotel-every-2-min",
        interval=timedelta(minutes=2),
        tags=["dataops", "hotel", "assignment-1"],
        description="Hotel booking cancellation pre-processing + EDA pipeline, scheduled every 2 minutes",
        parameters={"source": "auto"},
    )
