
from database import get_db_connection


def record_activity(
    event_type,
    description,
    destination_country=None,
    visa_type=None,
    appointment_city=None,
    applicant_count=0,
    emails_attempted=0,
    emails_sent=0,
    emails_failed=0
):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO monitoring_activity (
                event_type,
                description,
                destination_country,
                visa_type,
                appointment_city,
                applicant_count,
                emails_attempted,
                emails_sent,
                emails_failed
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            event_type,
            description,
            destination_country,
            visa_type,
            appointment_city,
            applicant_count,
            emails_attempted,
            emails_sent,
            emails_failed
        ))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


def get_dashboard_stats():
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                COUNT(*) AS registered_applicants,
                COUNT(*) FILTER (WHERE is_active = TRUE)
                    AS active_applicants
            FROM applicants
        """)

        applicant_result = cursor.fetchone()

        cursor.execute("""
            SELECT
                COALESCE(SUM(applicant_count), 0),
                COALESCE(SUM(emails_attempted), 0),
                COALESCE(SUM(emails_sent), 0),
                COALESCE(SUM(emails_failed), 0)
            FROM monitoring_activity
        """)

        activity_result = cursor.fetchone()

        return {
            "registered_applicants": applicant_result[0],
            "active_applicants": applicant_result[1],
            "total_matches": activity_result[0],
            "emails_attempted": activity_result[1],
            "emails_sent": activity_result[2],
            "emails_failed": activity_result[3]
        }

    finally:
        cursor.close()
        connection.close()


def get_recent_activity(limit=30):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                activity_id,
                event_type,
                description,
                destination_country,
                visa_type,
                appointment_city,
                applicant_count,
                emails_attempted,
                emails_sent,
                emails_failed,
                created_at
            FROM monitoring_activity
            ORDER BY created_at DESC, activity_id DESC
            LIMIT %s
        """, (limit,))

        rows = cursor.fetchall()

        return [
            {
                "activity_id": row[0],
                "event_type": row[1],
                "description": row[2],
                "destination_country": row[3],
                "visa_type": row[4],
                "appointment_city": row[5],
                "applicant_count": row[6],
                "emails_attempted": row[7],
                "emails_sent": row[8],
                "emails_failed": row[9],
                "created_at": row[10].isoformat()
            }
            for row in rows
        ]

    finally:
        cursor.close()
        connection.close()
