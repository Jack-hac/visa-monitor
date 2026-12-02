from security import get_current_applicant
from fastapi import Depends
from fastapi import APIRouter, HTTPException
from database import get_db_connection
from schemas import ApplicantRegister
from pwdlib import PasswordHash
from jose import jwt
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import os

load_dotenv()

router = APIRouter()

password_hash = PasswordHash.recommended()

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = "HS256"


# ---------------- REGISTRATION ----------------

@router.post("/register")
def register_applicant(applicant: ApplicantRegister):

    if applicant.destination_country not in ["Spain", "Greece"]:
        raise HTTPException(
            status_code=400,
            detail="Destination must be Spain or Greece"
        )

    if applicant.visa_type not in ["Tourist", "Visit"]:
        raise HTTPException(
            status_code=400,
            detail="Visa type must be Tourist or Visit"
        )

    hashed_password = password_hash.hash(applicant.password)

    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO applicants (
                full_name, email, password_hash,
                destination_country, visa_type, appointment_city
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING applicant_id;
            """,
            (
                applicant.full_name,
                applicant.email,
                hashed_password,
                applicant.destination_country,
                applicant.visa_type,
                applicant.appointment_city
            )
        )

        applicant_id = cursor.fetchone()[0]
        connection.commit()
        cursor.close()

        return {
            "message": "Registration successful!",
            "applicant_id": applicant_id
        }

    except Exception as error:

        if connection:
            connection.rollback()

        if "unique constraint" in str(error).lower():
            raise HTTPException(
                status_code=409,
                detail="This email is already registered"
            )

        raise HTTPException(
            status_code=500,
            detail="Registration failed"
        )

    finally:
        if connection:
            connection.close()


# ---------------- LOGIN ----------------

@router.post("/login")
def login_applicant(email: str, password: str):

    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT applicant_id, full_name, email, password_hash
            FROM applicants
            WHERE email = %s;
            """,
            (email,)
        )

        applicant = cursor.fetchone()
        cursor.close()

        if not applicant:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        applicant_id, full_name, applicant_email, stored_hash = applicant

        if not password_hash.verify(password, stored_hash):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        if not SECRET_KEY:
            raise HTTPException(
                status_code=500,
                detail="JWT secret key is not configured"
            )

        expiration = datetime.now(timezone.utc) + timedelta(hours=2)

        token = jwt.encode(
            {
                "sub": str(applicant_id),
                "email": applicant_email,
                "exp": expiration
            },
            SECRET_KEY,
            algorithm=ALGORITHM
        )

        return {
            "message": "Login successful!",
            "access_token": token,
            "token_type": "bearer",
            "applicant": {
                "applicant_id": applicant_id,
                "full_name": full_name,
                "email": applicant_email
            }
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Login failed"
        )

    finally:
        if connection:
            connection.close()

# ---------------- APPLICANT PROFILE ----------------

@router.get("/my-profile")
def my_profile(
    applicant_id: str = Depends(get_current_applicant)
):

    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                applicant_id,
                full_name,
                email,
                destination_country,
                visa_type,
                appointment_city,
                is_active,
                created_at
            FROM applicants
            WHERE applicant_id = %s;
            """,
            (applicant_id,)
        )

        applicant = cursor.fetchone()
        cursor.close()

        if not applicant:
            raise HTTPException(
                status_code=404,
                detail="Applicant not found"
            )

        return {
            "applicant_id": applicant[0],
            "full_name": applicant[1],
            "email": applicant[2],
            "destination_country": applicant[3],
            "visa_type": applicant[4],
            "appointment_city": applicant[5],
            "is_active": applicant[6],
            "created_at": applicant[7]
        }

    finally:
        if connection:
            connection.close()
