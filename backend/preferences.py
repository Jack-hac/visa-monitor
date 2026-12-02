
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import List
from database import get_db_connection
from security import get_current_applicant

router = APIRouter()


# Request structure
class CityPreferences(BaseModel):
    destination_country: str
    primary_city: str = Field(min_length=2, max_length=100)
    secondary_cities: List[str] = Field(default_factory=list)


# ---------------- SAVE PREFERENCES ----------------

@router.put("/my-preferences")
def save_preferences(
    preferences: CityPreferences,
    applicant_id: str = Depends(get_current_applicant)
):

    if preferences.destination_country not in ["Spain", "Greece"]:
        raise HTTPException(
            status_code=400,
            detail="Destination must be Spain or Greece"
        )

    cities = [preferences.primary_city] + preferences.secondary_cities

    # Remove extra spaces
    cities = [city.strip() for city in cities]

    if any(not city for city in cities):
        raise HTTPException(
            status_code=400,
            detail="City names cannot be empty"
        )

    # Prevent duplicate cities
    if len(cities) != len(set(city.lower() for city in cities)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate cities are not allowed"
        )

    if len(cities) > 10:
        raise HTTPException(
            status_code=400,
            detail="Maximum 10 cities are allowed"
        )

    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Update destination country
        cursor.execute(
            """
            UPDATE applicants
            SET destination_country = %s
            WHERE applicant_id = %s;
            """,
            (preferences.destination_country, applicant_id)
        )

        # Remove old city preferences
        cursor.execute(
            """
            DELETE FROM applicant_city_preferences
            WHERE applicant_id = %s;
            """,
            (applicant_id,)
        )

        # Insert new preferences
        for priority, city in enumerate(cities, start=1):

            cursor.execute(
                """
                INSERT INTO applicant_city_preferences
                (applicant_id, city_name, priority)
                VALUES (%s, %s, %s);
                """,
                (applicant_id, city, priority)
            )

        connection.commit()
        cursor.close()

        return {
            "message": "Preferences saved successfully!",
            "destination_country": preferences.destination_country,
            "primary_city": cities[0],
            "secondary_cities": cities[1:]
        }

    except Exception:
        if connection:
            connection.rollback()

        raise HTTPException(
            status_code=500,
            detail="Could not save preferences"
        )

    finally:
        if connection:
            connection.close()


# ---------------- GET PREFERENCES ----------------

@router.get("/my-preferences")
def get_preferences(
    applicant_id: str = Depends(get_current_applicant)
):

    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                destination_country,
                city_name,
                priority
            FROM applicants
            JOIN applicant_city_preferences
            USING (applicant_id)
            WHERE applicant_id = %s
            ORDER BY priority;
            """,
            (applicant_id,)
        )

        rows = cursor.fetchall()
        cursor.close()

        if not rows:
            return {
                "message": "No city preferences saved yet"
            }

        return {
            "destination_country": rows[0][0],
            "primary_city": rows[0][1],
            "secondary_cities": [
                row[1] for row in rows[1:]
            ]
        }

    finally:
        if connection:
            connection.close()
