
from database import get_db_connection


def create_applicants_table():
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applicants (
            applicant_id SERIAL PRIMARY KEY,
            full_name VARCHAR(100) NOT NULL,
            email VARCHAR(150) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            destination_country VARCHAR(30) NOT NULL,
            visa_type VARCHAR(30) NOT NULL,
            appointment_city VARCHAR(50) NOT NULL,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    connection.commit()

    cursor.close()
    connection.close()

    print("Applicants table created successfully!")


def create_city_preferences_table():
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applicant_city_preferences (
            preference_id SERIAL PRIMARY KEY,

            applicant_id INTEGER NOT NULL,

            city_name VARCHAR(100) NOT NULL,

            priority INTEGER NOT NULL CHECK (priority >= 1),

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (applicant_id)
                REFERENCES applicants(applicant_id)
                ON DELETE CASCADE,

            UNIQUE (applicant_id, city_name),

            UNIQUE (applicant_id, priority)
        );
    """)

    connection.commit()

    cursor.close()
    connection.close()

    print("City preferences table created successfully!")
