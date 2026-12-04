
from contextlib import asynccontextmanager
from fastapi import FastAPI
from dashboard_service import get_dashboard_stats, get_recent_activity
from models import create_applicants_table
from models import create_monitoring_activity_table
from models import create_city_preferences_table

from availability import create_availability_table
from availability import router as availability_router

from preferences import router as preferences_router
from auth import router as auth_router

from database import get_db_connection

from scheduler import (
    initialize_scheduler,
    shutdown_scheduler,
    start_scheduler,
    pause_scheduler,
    resume_scheduler,
    stop_scheduler,
    get_monitoring_status,
    mark_connection_expired,
    restore_connection
)


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

create_applicants_table()
create_city_preferences_table()
create_availability_table()
create_monitoring_activity_table()


# ==========================================
# FASTAPI LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    print("Starting  Visa Monitor...")

    initialize_scheduler()

    yield

    print("Stopping  Visa Monitor...")

    shutdown_scheduler()


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title=" Visa Monitoring System",
    description="Visa appointment availability and notification platform",
    version="1.0.0",
    lifespan=lifespan
)


# ==========================================
# REGISTER ROUTERS
# ==========================================

app.include_router(auth_router)
app.include_router(availability_router)
app.include_router(preferences_router)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {
        "message": " Visa Monitoring System is running",
        "supported_destinations": ["Spain", "Greece"],
        "visa_category": "Tourist / Visit"
    }


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health_check():

    return {
        "status": "healthy"
    }


# ==========================================
# DATABASE TEST
# ==========================================

@app.get("/test-db")
def test_database():

    connection = None

    try:

        connection = get_db_connection()

        cursor = connection.cursor()
        cursor.execute("SELECT version();")

        database_version = cursor.fetchone()[0]

        cursor.close()

        return {
            "status": "success",
            "message": "PostgreSQL connected successfully!",
            "database_version": database_version
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }

    finally:

        if connection:
            connection.close()


# ==========================================
# START MONITORING
# ==========================================

@app.post("/monitor/start")
def start_monitoring():

    return start_scheduler()


# ==========================================
# PAUSE MONITORING
# ==========================================

@app.post("/monitor/pause")
def pause_monitoring():

    return pause_scheduler()


# ==========================================
# RESUME MONITORING
# ==========================================

@app.post("/monitor/resume")
def resume_monitoring():

    return resume_scheduler()


# ==========================================
# STOP MONITORING
# ==========================================

@app.post("/monitor/stop")
def stop_monitoring():

    return stop_scheduler()


# ==========================================
# MONITORING STATUS
# ==========================================

@app.get("/monitor/status")
def monitoring_status():

    return get_monitoring_status()
# ==========================================
# DASHBOARD STATISTICS
# ==========================================

@app.get("/dashboard/stats")
def dashboard_stats():
    return get_dashboard_stats()


# ==========================================
# RECENT ACTIVITY
# ==========================================

@app.get("/dashboard/activity")
def dashboard_activity():
    return get_recent_activity(limit=30)
# ==========================================
# TEST CONNECTION EXPIRY
# ==========================================

@app.post("/monitor/test-expire")
def test_connection_expiry():

    mark_connection_expired(
        reason="Simulated connection expiry for testing."
    )

    return {
        "message": "Connection expiry simulated successfully.",
        "state": get_monitoring_status()["state"]
    }


# ==========================================
# TEST CONNECTION RESTORATION
# ==========================================

@app.post("/monitor/test-restore")
def test_connection_restoration():

    return restore_connection()