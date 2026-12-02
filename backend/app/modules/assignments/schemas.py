from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ClassOut(ORMModel):
    id: int
    name: str
    grade: int | None
    academic_year: str | None = None
    students_count: int = 0


class PersonEditIn(BaseModel):
    """Данные человека не из SkolStream. Меняются только переданные поля, null очищает значение."""

    last_name: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    gender: Literal['male', 'female'] | None = None
    birth_date: date | None = None
    class_id: int | None = None
    is_student: bool | None = None
    is_employee: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)


class PersonEditOut(BaseModel):
    id: int
    last_name: str
    first_name: str
    middle_name: str
    email: str | None
    gender: str | None
    birth_date: date | None
    class_id: int | None
    is_student: bool
    is_employee: bool
    has_account: bool
    has_password: bool


class AssignmentIn(BaseModel):
    test_id: int
    class_id: int
    title: str = Field(default='', max_length=500)


class AssignmentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    is_active: bool | None = None
    closes_at: datetime | None = None


class AssignmentOut(BaseModel):
    id: int
    title: str
    test_id: int
    test_title: str
    test_code: str
    needs_birth_date: bool = False
    class_id: int | None
    class_name: str | None
    is_active: bool
    closes_at: datetime | None
    created_at: datetime
    total: int = 0
    assigned: int = 0
    in_progress: int = 0
    submitted: int = 0


class StudentOut(BaseModel):
    person_id: int
    full_name: str
    class_name: str | None
    birth_date: date | None
    gender: str | None


class AttemptRow(BaseModel):
    id: int
    status: str
    student: StudentOut
    started_at: datetime | None
    submitted_at: datetime | None
    duration: int | None
    result_status: str | None
    result_error: str | None
    summary: dict


class AssignmentDetail(AssignmentOut):
    attempts: list[AttemptRow]


class AssignmentSyncIn(BaseModel):
    class_id: int = Field(gt=0)


class AssignmentSyncOut(AssignmentDetail):
    added: int


class AnswerView(BaseModel):
    question_id: int
    order: int
    text: str
    question_type: str
    answer: str | None


class AttemptDetail(AttemptRow):
    assignment_id: int
    assignment_title: str
    test_code: str
    test_title: str
    result: dict | None
    answers: list[AnswerView]


class AddStudentsIn(BaseModel):
    person_ids: list[int] = Field(min_length=1, max_length=100)


class BirthDateIn(BaseModel):
    birth_date: date | None


class PsychologistOut(BaseModel):
    user_id: int
    person_id: int | None
    full_name: str
    email: str


class PsychologistsIn(BaseModel):
    person_ids: list[int] = Field(max_length=100)
