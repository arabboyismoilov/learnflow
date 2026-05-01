from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime, Enum, Float, Table
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime
import enum

Base = declarative_base()

class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"

class SyncStatus(str, enum.Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PENDING = "PENDING"

class AttemptStatus(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    AUTO_SUBMITTED = "AUTO_SUBMITTED"

class TestStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"

# Many-to-many link for User and Group
user_group = Table(
    'user_group', Base.metadata,
    Column('id', Integer, primary_key=True),
    Column('user_id', Integer, ForeignKey('users.id')),
    Column('group_id', Integer, ForeignKey('groups.id'))
)

teacher_group = Table(
    'teacher_group', Base.metadata,
    Column('id', Integer, primary_key=True),
    Column('user_id', Integer, ForeignKey('users.id')),
    Column('group_id', Integer, ForeignKey('groups.id'))
)

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    role = Column(Enum(UserRole))
    moodle_user_id = Column(Integer, nullable=True)
    student_code = Column(String, nullable=True)
    employee_code = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    groups = relationship("Group", secondary=user_group, back_populates="students")
    teaching_groups = relationship("Group", secondary=teacher_group, back_populates="teachers")
    created_groups = relationship("Group", back_populates="creator")
    created_subjects = relationship("Subject", back_populates="creator")
    created_tests = relationship("Test", back_populates="creator")
    attempts = relationship("StudentAttempt", back_populates="student")

class Group(Base):
    __tablename__ = "groups"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    description = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey('users.id'))
    
    creator = relationship("User", back_populates="created_groups")
    students = relationship("User", secondary=user_group, back_populates="groups")
    teachers = relationship("User", secondary=teacher_group, back_populates="teaching_groups")

    @property
    def student_count(self):
        return len(self.students)
    assignments = relationship("TestAssignment", back_populates="group")

class Subject(Base):
    __tablename__ = "subjects"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    created_by = Column(Integer, ForeignKey('users.id'))
    moodle_course_id = Column(Integer, nullable=True)
    
    creator = relationship("User", back_populates="created_subjects")
    tests = relationship("Test", back_populates="subject")

class Test(Base):
    __tablename__ = "tests"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    description = Column(String, nullable=True)
    subject_id = Column(Integer, ForeignKey('subjects.id'))
    created_by = Column(Integer, ForeignKey('users.id'))
    duration_minutes = Column(Integer)
    total_score = Column(Float, default=0.0)
    status = Column(Enum(TestStatus), default=TestStatus.DRAFT)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    subject = relationship("Subject", back_populates="tests")
    creator = relationship("User", back_populates="created_tests")
    questions = relationship("Question", back_populates="test", cascade="all, delete-orphan")

    @property
    def question_count(self):
        return len(self.questions)
    assignments = relationship("TestAssignment", back_populates="test")

class Question(Base):
    __tablename__ = "questions"
    
    id = Column(Integer, primary_key=True, index=True)
    test_id = Column(Integer, ForeignKey('tests.id'))
    question_text = Column(String)
    score = Column(Float)
    order_number = Column(Integer)
    
    test = relationship("Test", back_populates="questions")
    options = relationship("QuestionOption", back_populates="question", cascade="all, delete-orphan")

class QuestionOption(Base):
    __tablename__ = "question_options"
    
    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey('questions.id'))
    option_text = Column(String)
    is_correct = Column(Boolean, default=False)
    
    question = relationship("Question", back_populates="options")

class TestAssignment(Base):
    __tablename__ = "test_assignments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True)
    test_id = Column(Integer, ForeignKey('tests.id'))
    group_id = Column(Integer, ForeignKey('groups.id'))
    moodle_assignment_id = Column(Integer, nullable=True)

    start_time = Column(DateTime)
    end_time = Column(DateTime)
    max_attempts = Column(Integer, default=1)
    passing_score = Column(Float, default=60.0)
    is_synced = Column(Boolean, default=False)

    
    test = relationship("Test", back_populates="assignments")
    group = relationship("Group", back_populates="assignments")
    attempts = relationship("StudentAttempt", back_populates="assignment")

    @property
    def test_title(self):
        return self.test.title if self.test else None

    @property
    def duration_minutes(self):
        return self.test.duration_minutes if self.test else 0

    # passing_score is now a column above

    @property
    def question_count(self):
        return self.test.question_count if self.test else 0

    @property
    def group_name(self):
        return self.group.name if self.group else None

class StudentAttempt(Base):
    __tablename__ = "student_attempts"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey('users.id'))
    assignment_id = Column(Integer, ForeignKey('test_assignments.id'), nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)
    status = Column(Enum(AttemptStatus), default=AttemptStatus.IN_PROGRESS)
    total_score = Column(Float, default=0.0)
    is_synced = Column(Boolean, default=False)

    
    student = relationship("User", back_populates="attempts")
    assignment = relationship("TestAssignment", back_populates="attempts")

    @property
    def test(self):
        return self.assignment.test if self.assignment else None

    @property
    def test_id(self):
        return self.assignment.test_id if self.assignment else None

    answers = relationship("StudentAnswer", back_populates="attempt")

class StudentAnswer(Base):
    __tablename__ = "student_answers"
    
    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, ForeignKey('student_attempts.id'))
    question_id = Column(Integer, ForeignKey('questions.id'))
    selected_option_id = Column(Integer, ForeignKey('question_options.id'))
    is_correct = Column(Boolean)
    
    attempt = relationship("StudentAttempt", back_populates="answers")
    question = relationship("Question")

    @property
    def question_text(self):
        return self.question.question_text if self.question else None

    @property
    def selected_option_text(self):
        if not self.question: return None
        opt = next((o for o in self.question.options if o.id == self.selected_option_id), None)
        return opt.option_text if opt else None

    @property
    def correct_option_text(self):
        if not self.question: return None
        opt = next((o for o in self.question.options if o.is_correct), None)
        return opt.option_text if opt else None

class MoodleSyncLog(Base):
    __tablename__ = "moodle_sync_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey('users.id'))
    assignment_id = Column(Integer, ForeignKey('test_assignments.id'))
    sync_status = Column(Enum(SyncStatus))
    synced_at = Column(DateTime, default=datetime.utcnow)
    failure_reason = Column(String, nullable=True)

    student = relationship("User")
    assignment = relationship("TestAssignment")

    @property
    def student_full_name(self):
        return self.student.full_name if self.student else None


