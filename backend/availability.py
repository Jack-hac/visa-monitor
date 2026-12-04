
from pydantic import BaseModel
from typing import Literal
from database import get_db_connection
from fastapi import APIRouter, HTTPException
from email_service import send_email
from datetime import datetime
from dashboard_service import record_activity


def create_availability_table():

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS appointment_availability (
                availability_id SERIAL PRIMARY KEY,
                destination_country VARCHAR(30) NOT NULL,
                visa_type VARCHAR(30) NOT NULL,
                appointment_city VARCHAR(100) NOT NULL,
                is_available BOOLEAN NOT NULL DEFAULT FALSE,
                detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        connection.commit()
        print("Appointment availability table created successfully")

    except Exception as error:
        connection.rollback()
        print("Error creating availability table:", error)

    finally:
        cursor.close()
        connection.close()


router = APIRouter()


class AvailabilityInput(BaseModel):
    destination_country: Literal["Spain", "Greece"]
    visa_type: Literal["Tourist", "Visit"]
    appointment_city: str
    is_available: bool


def process_availability(data: AvailabilityInput):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        # STEP 1: Check previous availability

        cursor.execute("""
            SELECT availability_id, is_available
            FROM appointment_availability
            WHERE destination_country = %s
            AND visa_type = %s
            AND appointment_city = %s
            ORDER BY availability_id DESC
            LIMIT 1
        """, (
            data.destination_country,
            data.visa_type,
            data.appointment_city
        ))

        previous_record = cursor.fetchone()

        newly_available = False

        # STEP 2: Insert or update availability

        if previous_record is None:

            if data.is_available:
                newly_available = True

            cursor.execute("""
                INSERT INTO appointment_availability
                (destination_country, visa_type, appointment_city, is_available)
                VALUES (%s, %s, %s, %s)
            """, (
                data.destination_country,
                data.visa_type,
                data.appointment_city,
                data.is_available
            ))

        else:

            previous_status = previous_record[1]

            if not previous_status and data.is_available:
                newly_available = True

            cursor.execute("""
                UPDATE appointment_availability
                SET is_available = %s,
                    last_checked_at = CURRENT_TIMESTAMP
                WHERE availability_id = %s
            """, (
                data.is_available,
                previous_record[0]
            ))

        # STEP 3: Initialize matching counts

        matching_counts = {
            "total_matches": 0,
            "primary_matches": 0,
            "secondary_matches": 0
        }

        matching_emails = []

        # STEP 4: Find matching applicants

        if newly_available:

            cursor.execute("""
                SELECT
                    COUNT(DISTINCT a.applicant_id),
                    COUNT(DISTINCT a.applicant_id)
                        FILTER (WHERE p.priority = 1),
                    COUNT(DISTINCT a.applicant_id)
                        FILTER (WHERE p.priority > 1)
                FROM applicants a
                JOIN applicant_city_preferences p
                ON a.applicant_id = p.applicant_id
                WHERE a.is_active = TRUE
                AND a.destination_country = %s
                AND a.visa_type = %s
                AND LOWER(p.city_name) = LOWER(%s)
            """, (
                data.destination_country,
                data.visa_type,
                data.appointment_city
            ))

            result = cursor.fetchone()

            matching_counts = {
                "total_matches": result[0],
                "primary_matches": result[1],
                "secondary_matches": result[2]
            }

            # STEP 5: Retrieve matching email addresses

            cursor.execute("""
                SELECT DISTINCT a.email, p.priority
                FROM applicants a
                JOIN applicant_city_preferences p
                ON a.applicant_id = p.applicant_id
                WHERE a.is_active = TRUE
                AND a.destination_country = %s
                AND a.visa_type = %s
                AND LOWER(p.city_name) = LOWER(%s)
                ORDER BY p.priority ASC
            """, (
                data.destination_country,
                data.visa_type,
                data.appointment_city
            ))

            matching_emails = cursor.fetchall()

        # STEP 6: Save database changes

        connection.commit()

        # STEP 7: Send notifications

        notification_counts = {
            "attempted": 0,
            "sent": 0,
            "failed": 0
        }

        if newly_available:

            for applicant_email, priority in matching_emails:

                city_priority = (
                    "Primary city"
                    if priority == 1
                    else "Secondary city"
                )

                subject = (
                    f"Visa Appointment Availability - "
                    f"{data.appointment_city}"
                )

                body = f"""
Hello,

An appointment availability change has been detected.

Destination: {data.destination_country}
Visa type: {data.visa_type}
Appointment city: {data.appointment_city}
Your city preference: {city_priority}

Detected at: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

Please visit the official appointment provider
to verify the current availability.

Availability is not guaranteed to remain available
when you visit the provider.

Regards,
 Visa Monitor
"""

                notification_counts["attempted"] += 1

                email_sent = send_email(
                    to_email=applicant_email,
                    subject=subject,
                    body=body
                )

                if email_sent:
                    notification_counts["sent"] += 1
                else:
                    notification_counts["failed"] += 1
        # STEP 8: Record dashboard activity safely

        availability_status = (
            "Available" if data.is_available else "Not available"
        )

        event_description = (
            f"{data.destination_country} {data.visa_type} appointment "
            f"in {data.appointment_city}: {availability_status}"
        )

        if newly_available:
            event_description += " — Newly available"

        try:
            record_activity(
                event_type="availability_check",
                description=event_description,
                destination_country=data.destination_country,
                visa_type=data.visa_type,
                appointment_city=data.appointment_city,
                applicant_count=matching_counts["total_matches"],
                emails_attempted=notification_counts["attempted"],
                emails_sent=notification_counts["sent"],
                emails_failed=notification_counts["failed"]
            )

        except Exception as activity_error:
            print("Dashboard activity recording failed:", activity_error)
        return {
            "message": "Availability checked successfully",
            "city": data.appointment_city,
            "current_availability": data.is_available,
            "newly_available": newly_available,
            "matching_applicants": matching_counts,
            "email_notifications": notification_counts
        }

    except Exception as error:

        connection.rollback()
        raise error

    finally:
        cursor.close()
        connection.close()


@router.post("/test-availability")
def test_availability(data: AvailabilityInput):

    try:
        return process_availability(data)

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
