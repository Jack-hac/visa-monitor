
from pydantic import BaseModel, EmailStr, Field


class ApplicantRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)

    destination_country: str
    visa_type: str
    appointment_city: str
