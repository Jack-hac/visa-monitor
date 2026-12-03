
from contextlib import asynccontextmanager
from fastapi import FastAPI

from models import create_applicants_table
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
)


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

create_applicants_table()
create_city_preferences_table()
create_availability_table()


# ==========================================
# FASTAPI LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    print("Starting Pakistan Visa Monitor...")

    initialize_scheduler()

    yield

    print("Stopping Pakistan Visa Monitor...")

    shutdown_scheduler()


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Pakistan Visa Monitoring System",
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
        "message": "Pakistan Visa Monitoring System is running",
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
