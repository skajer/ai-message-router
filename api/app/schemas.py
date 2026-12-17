"""Format requestu i odpowiedzi. FastAPI używa go do walidacji i do Swaggera."""

from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.departments import Department


class MessageIn(BaseModel):
    email: EmailStr = Field(
        description="Adres nadawcy, trafia do nagłówka Reply-To.", examples=["jan.nowak@example.com"]
    )
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)] = Field(
        description="Treść wiadomości.", examples=["Nie działa mi komputer"]
    )


class MessageOut(BaseModel):
    department: Department = Field(description="Dział, do którego wysłano maila.")
    reply_to: EmailStr = Field(description="Wartość nagłówka Reply-To.")
    subject: str = Field(description="Temat maila napisany przez agenta.")
    reason: str = Field(description="Uzasadnienie wyboru działu.")
    routed_by: Literal["agent", "fallback"] = Field(
        description="`agent`: mail wysłał agent narzędziem. `fallback`: agent nie użył narzędzia, "
        "więc kod przekazał wiadomość na `other@example.com`."
    )


class ErrorOut(BaseModel):
    detail: str
