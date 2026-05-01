from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime
from .models import UserRole, TestStatus, AttemptStatus, SyncStatus

# --- Auth Schemas ---
class Token(BaseModel):
    access_token: str
    token_type: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenData(BaseModel):
    email: Optional[str] = None

# --- User Schemas ---
class UserBase(BaseModel):
    full_name: str
    email: EmailStr
    role: UserRole
    moodle_user_id: Optional[int] = None
    student_code: Optional[str] = None
    employee_code: Optional[str] = None

class UserCreate(UserBase):
    password: str

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    role: Optional[UserRole] = None
    moodle_user_id: Optional[int] = None
    student_code: Optional[str] = None
    employee_code: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None

class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

# --- Group Schemas ---
class GroupBase(BaseModel):
    name: str
    description: Optional[str] = None

class GroupCreate(GroupBase):
    pass

class GroupUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class GroupResponse(GroupBase):
    id: int
    created_by: int
    student_count: int
    
    class Config:
        from_attributes = True

# --- Subject & Test Schemas ---
class SubjectBase(BaseModel):
    name: str
    moodle_course_id: Optional[int] = None

class SubjectCreate(SubjectBase):
    pass

class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    moodle_course_id: Optional[int] = None

class SubjectResponse(SubjectBase):
    id: int
    created_by: int
    moodle_course_id: Optional[int] = None

    class Config:
        from_attributes = True

class TestBase(BaseModel):
    title: str
    description: Optional[str] = None
    subject_id: int
    duration_minutes: int

class TestCreate(TestBase):
    pass

class TestUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    duration_minutes: Optional[int] = None
    status: Optional[TestStatus] = None

class TestResponse(TestBase):
    id: int
    created_by: int
    status: TestStatus
    created_at: datetime
    question_count: int

    class Config:
        from_attributes = True

# --- Question Schemas ---
class OptionBase(BaseModel):
    option_text: str
    is_correct: bool

class OptionCreate(OptionBase):
    pass

class OptionResponse(OptionBase):
    id: int
    
    class Config:
        from_attributes = True

class StudentOptionResponse(BaseModel):
    id: int
    option_text: str

    class Config:
        from_attributes = True

class QuestionBase(BaseModel):
    question_text: str
    score: float
    order_number: int

class QuestionCreate(QuestionBase):
    options: List[OptionCreate]

class BulkQuestionCreate(BaseModel):
    questions: List[QuestionCreate]

class QuestionUpdate(BaseModel):
    question_text: Optional[str] = None
    score: Optional[float] = None
    order_number: Optional[int] = None
    options: Optional[List[OptionCreate]] = None

class QuestionResponse(QuestionBase):
    id: int
    test_id: int
    options: List[OptionResponse]

    class Config:
        from_attributes = True

class StudentQuestionResponse(BaseModel):
    id: int
    question_text: str
    order_number: int
    options: List[StudentOptionResponse]

    class Config:
        from_attributes = True

class StudentTestDetail(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    duration_minutes: int
    
    class Config:
        from_attributes = True

class StudentTestFull(StudentTestDetail):
    questions: List[StudentQuestionResponse]

    class Config:
        from_attributes = True

# --- Moodle Schemas ---
class MoodleAssignmentResponse(BaseModel):
    moodle_assignment_id: int
    moodle_assignment_name: str

# --- Assignment Schemas ---
class TestAssignmentBase(BaseModel):
    name: Optional[str] = None
    test_id: int
    group_id: int
    start_time: datetime
    end_time: datetime
    max_attempts: int = 1
    passing_score: float = 60.0
    moodle_assignment_id: Optional[int] = None


class TestAssignmentCreate(TestAssignmentBase):
    pass

class TestAssignmentResponse(TestAssignmentBase):
    id: int
    test_title: Optional[str] = None
    group_name: Optional[str] = None
    duration_minutes: Optional[int] = None
    question_count: Optional[int] = None
    is_synced: bool

    
    class Config:
        from_attributes = True

class StudentAssignmentFull(TestAssignmentResponse):
    test: StudentTestFull

    class Config:
        from_attributes = True

class RemainingAttemptsResponse(BaseModel):
    assignment_id: int
    max_attempts: int
    used_attempts: int
    remaining_attempts: int

# --- Attempt & Answer Schemas ---
class AnswerSubmit(BaseModel):
    question_id: int
    selected_option_id: int

class AttemptSubmit(BaseModel):
    answers: List[AnswerSubmit]

class StudentAnswerResponse(BaseModel):
    id: int
    question_id: int
    selected_option_id: int
    is_correct: bool
    
    # Optional: include texts for breakdown
    question_text: Optional[str] = None
    selected_option_text: Optional[str] = None
    correct_option_text: Optional[str] = None

    class Config:
        from_attributes = True

class AttemptResponse(BaseModel):
    id: int
    student_id: int
    test_id: int
    assignment_id: Optional[int] = None
    started_at: datetime
    submitted_at: Optional[datetime]
    status: AttemptStatus
    total_score: float
    is_synced: bool
    answers: List[StudentAnswerResponse] = []


    class Config:
        from_attributes = True

class TeacherAttemptResponse(AttemptResponse):
    student: UserResponse

    class Config:
        from_attributes = True

class MoodleCourseResponse(BaseModel):
    moodle_course_id: int
    moodle_course_name: str

class MoodleAssignmentResponse(BaseModel):
    moodle_assignment_id: int
    moodle_assignment_name: str

class MoodleUserResponse(BaseModel):
    moodle_user_id: int
    fullname: str
    email: str
    role: str

class SyncLogResponse(BaseModel):
    id: int
    student_id: int
    assignment_id: int
    sync_status: SyncStatus
    synced_at: datetime
    failure_reason: Optional[str] = None
    student_full_name: Optional[str] = None

    class Config:
        from_attributes = True

class SyncStatusResponse(BaseModel):
    assignment_id: int
    total_students: int
    synced_count: int
    failed_count: int
    not_synced_count: int
    logs: List[SyncLogResponse]
class StudentSyncedAssignmentResponse(BaseModel):
    assignment_id: int
    assignment_name: Optional[str] = None
    test_title: str
    synced_attempt: AttemptResponse

    class Config:
        from_attributes = True

class TeacherSyncedAttemptInfo(BaseModel):
    attempt_id: int
    student_name: str
    student_email: str
    score: float
    is_passed: bool
    submitted_at: Optional[datetime]

class TeacherSyncedAssignmentResponse(BaseModel):
    assignment_id: int
    assignment_name: Optional[str] = None
    test_title: str
    group_name: str
    total_synced: int
    passed_count: int
    failed_count: int
    synced_attempts: List[TeacherSyncedAttemptInfo]

    class Config:
        from_attributes = True

