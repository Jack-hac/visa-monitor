
from contextlib import asynccontextmanager
from fastapi import FastAPI

from models import create_applicants_table
from models import create_city_preferences_table

from availability import create_availability_table
from availability import router as availability_router

from preferences import router as preferences_router
from auth import router as auth_router

from database import get_db_connection

from scheduler import start_scheduler, stop_scheduler


# Database initialization
create_applicants_table()
create_city_preferences_table()
create_availability_table()


# Scheduler startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):

    print("Starting Pakistan Visa Monitor...")

    start_scheduler()

    yield

    print("Stopping Pakistan Visa Monitor...")

    stop_scheduler()


# FastAPI application
app = FastAPI(
    title="Pakistan Visa Monitoring System",
    description="Visa appointment availability and notification platform",
    version="1.0.0",
    lifespan=lifespan
)


# Register routers
app.include_router(auth_router)
app.include_router(availability_router)
app.include_router(preferences_router)


@app.get("/")
def home():
    return {
        "message": "Pakistan Visa Monitoring System is running",
        "supported_destinations": ["Spain", "Greece"],
        "visa_category": "Tourist / Visit"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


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
