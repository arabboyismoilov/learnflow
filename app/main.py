from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
import csv
import io
from typing import List, Optional
from datetime import datetime

from . import models, schemas, auth, database, moodle
from .database import get_db, init_db
from .models import UserRole, TestStatus, AttemptStatus

app = FastAPI(title="Online Assessment System API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    init_db()
    # Create default admin if not exists
    db = database.SessionLocal()
    admin = db.query(models.User).filter(models.User.role == UserRole.ADMIN).first()
    if not admin:
        default_admin = models.User(
            full_name="System Admin",
            email="admin@example.com",
            password_hash=auth.get_password_hash("admin123"),
            role=UserRole.ADMIN
        )
        db.add(default_admin)
        db.commit()
    db.close()

# --- Auth ---
@app.post("/auth/login", response_model=schemas.Token, tags=["Auth"])
def login(login_data: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == login_data.email).first()
    if not user or not auth.verify_password(login_data.password, user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    access_token = auth.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/me", response_model=schemas.UserResponse, tags=["Auth"])
def read_users_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user

# --- Admin: User Management ---
@app.post("/admin/users", response_model=schemas.UserResponse, tags=["Admin: Users"])
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db), 
                admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    new_user = models.User(
        full_name=user.full_name,
        email=user.email,
        password_hash=auth.get_password_hash(user.password),
        role=user.role,
        moodle_user_id=user.moodle_user_id,
        student_code=user.student_code,
        employee_code=user.employee_code
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.get("/admin/users", response_model=List[schemas.UserResponse], tags=["Admin: Users"])
def list_users(role: Optional[UserRole] = None, db: Session = Depends(get_db),
               admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    query = db.query(models.User)
    if role:
        query = query.filter(models.User.role == role)
    return query.all()

@app.put("/admin/users/{user_id}", response_model=schemas.UserResponse, tags=["Admin: Users"])
def update_user(user_id: int, user_update: schemas.UserUpdate, db: Session = Depends(get_db),
                admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    update_data = user_update.dict(exclude_unset=True)
    if "password" in update_data:
        update_data["hashed_password"] = auth.get_password_hash(update_data.pop("password"))
        
    for var, value in update_data.items():
        setattr(db_user, var, value)
    
    db.commit()
    db.refresh(db_user)
    return db_user

@app.delete("/admin/users/{user_id}", tags=["Admin: Users"])
def delete_user(user_id: int, db: Session = Depends(get_db),
                admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(db_user)
    db.commit()
    return {"message": "User deleted"}

@app.post("/admin/groups", response_model=schemas.GroupResponse, tags=["Admin: Groups"])
def create_group(group: schemas.GroupCreate, db: Session = Depends(get_db),
                 admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    new_group = models.Group(**group.dict(), created_by=admin.id)
    db.add(new_group)
    db.commit()
    db.refresh(new_group)
    return new_group

@app.get("/admin/groups", response_model=List[schemas.GroupResponse], tags=["Admin: Groups"])
def list_groups(db: Session = Depends(get_db),
                admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    return db.query(models.Group).all()

@app.put("/admin/groups/{group_id}", response_model=schemas.GroupResponse, tags=["Admin: Groups"])
def update_group(group_id: int, group_update: schemas.GroupUpdate, db: Session = Depends(get_db),
                 admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not db_group:
        raise HTTPException(status_code=404, detail="Group not found")
    
    for var, value in group_update.dict(exclude_unset=True).items():
        setattr(db_group, var, value)
    
    db.commit()
    db.refresh(db_group)
    return db_group

@app.delete("/admin/groups/{group_id}", tags=["Admin: Groups"])
def delete_group(group_id: int, db: Session = Depends(get_db),
                 admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not db_group:
        raise HTTPException(status_code=404, detail="Group not found")
    db.delete(db_group)
    db.commit()
    return {"message": "Group deleted"}

@app.post("/admin/groups/{group_id}/teachers/{teacher_id}", tags=["Admin: Groups"])
def assign_teacher_to_group(group_id: int, teacher_id: int, db: Session = Depends(get_db),
                            admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    teacher = db.query(models.User).filter(models.User.id == teacher_id, models.User.role == UserRole.TEACHER).first()
    
    if not group or not teacher:
        raise HTTPException(status_code=404, detail="Group or Teacher not found")
    
    if teacher not in group.teachers:
        group.teachers.append(teacher)
        db.commit()
    
    return {"message": f"Teacher {teacher.full_name} assigned to group {group.name}"}

@app.delete("/admin/groups/{group_id}/teachers/{teacher_id}", tags=["Admin: Groups"])
def remove_teacher_from_group(group_id: int, teacher_id: int, db: Session = Depends(get_db),
                              admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    teacher = db.query(models.User).filter(models.User.id == teacher_id).first()
    
    if not group or not teacher:
        raise HTTPException(status_code=404, detail="Group or Teacher not found")
    
    if teacher in group.teachers:
        group.teachers.remove(teacher)
        db.commit()
    
    return {"message": "Teacher removed from group"}

@app.get("/admin/groups/{group_id}/teachers", response_model=List[schemas.UserResponse], tags=["Admin: Groups"])
def list_group_teachers(group_id: int, db: Session = Depends(get_db),
                        admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return group.teachers

@app.get("/admin/groups/{group_id}/students", response_model=List[schemas.UserResponse], tags=["Admin: Groups"])
def list_group_students(group_id: int, db: Session = Depends(get_db),
                        current_user: models.User = Depends(auth.check_role([UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return group.students

@app.delete("/admin/groups/{group_id}/students/{student_id}", tags=["Admin: Groups"])
def remove_student_from_group(group_id: int, student_id: int, db: Session = Depends(get_db),
                              admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not group or not student:
        raise HTTPException(status_code=404, detail="Group or Student not found")
    
    if student in group.students:
        group.students.remove(student)
        db.commit()
    return {"message": "Student removed from group"}

@app.post("/admin/groups/{group_id}/students/{student_id}", tags=["Admin: Groups"])
def add_student_to_group(group_id: int, student_id: int, db: Session = Depends(get_db),
                         admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    student = db.query(models.User).filter(models.User.id == student_id, models.User.role == UserRole.STUDENT).first()
    if not group or not student:
        raise HTTPException(status_code=404, detail="Group or Student not found")
    
    group.students.append(student)
    db.commit()
    return {"message": "Student added to group"}

# --- Admin: Subject Management ---
@app.post("/admin/subjects", response_model=schemas.SubjectResponse, tags=["Admin: Subjects"])
def create_subject(subject: schemas.SubjectCreate, db: Session = Depends(get_db),
                   admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    new_subject = models.Subject(**subject.dict(), created_by=admin.id)
    db.add(new_subject)
    db.commit()
    db.refresh(new_subject)
    return new_subject

@app.get("/admin/subjects", response_model=List[schemas.SubjectResponse], tags=["Admin: Subjects"])
def list_admin_subjects(db: Session = Depends(get_db),
                        admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    return db.query(models.Subject).all()

@app.put("/admin/subjects/{subject_id}", response_model=schemas.SubjectResponse, tags=["Admin: Subjects"])
def update_subject(subject_id: int, subject_update: schemas.SubjectUpdate, db: Session = Depends(get_db),
                   admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_subj = db.query(models.Subject).filter(models.Subject.id == subject_id).first()
    if not db_subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    
    for var, value in subject_update.dict(exclude_unset=True).items():
        setattr(db_subj, var, value)
    
    db.commit()
    db.refresh(db_subj)
    return db_subj

@app.delete("/admin/subjects/{subject_id}", tags=["Admin: Subjects"])
def delete_subject(subject_id: int, db: Session = Depends(get_db),
                   admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    db_subj = db.query(models.Subject).filter(models.Subject.id == subject_id).first()
    if not db_subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    db.delete(db_subj)
    db.commit()
    return {"message": "Subject deleted"}

@app.get("/admin/moodle/courses", response_model=List[schemas.MoodleCourseResponse], tags=["Admin: Moodle"])
def list_moodle_courses(admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    token = moodle.get_admin_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not connect to Moodle")
    return moodle.get_moodle_courses(token)

@app.get("/admin/moodle/users", response_model=List[schemas.MoodleUserResponse], tags=["Admin: Moodle"])
def list_moodle_users(role: Optional[str] = None, admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    token = moodle.get_admin_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not connect to Moodle")
    return moodle.get_all_moodle_users(token, role)

@app.post("/admin/system/clear-database", tags=["Admin: System"])
def clear_database(db: Session = Depends(get_db),
                   admin: models.User = Depends(auth.check_role([UserRole.ADMIN]))):
    try:
        # Delete in order to satisfy foreign keys
        db.query(models.MoodleSyncLog).delete()
        db.query(models.StudentAnswer).delete()
        db.query(models.StudentAttempt).delete()
        db.query(models.TestAssignment).delete()
        db.query(models.QuestionOption).delete()
        db.query(models.Question).delete()
        db.query(models.Test).delete()
        db.query(models.Subject).delete()
        
        # Many-to-many tables
        db.execute(models.user_group.delete())
        db.execute(models.teacher_group.delete())
        
        db.query(models.Group).delete()
        
        # Delete all users except ADMIN
        db.query(models.User).filter(models.User.role != UserRole.ADMIN).delete()
        
        db.commit()
        return {"message": "Database cleared successfully. All data except Admin users has been removed."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database clear failed: {str(e)}")


# --- Teacher: Content Management ---
@app.get("/teacher/subjects", response_model=List[schemas.SubjectResponse], tags=["Teacher: Subjects"])
def list_teacher_subjects(db: Session = Depends(get_db),
                          teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    # Teachers can see all subjects to create tests for them
    return db.query(models.Subject).all()

@app.get("/teacher/subjects/{subject_id}/moodle-assignments", response_model=List[schemas.MoodleAssignmentResponse], tags=["Teacher: Subjects"])
def list_moodle_assignments(subject_id: int, db: Session = Depends(get_db),
                            teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    subject = db.query(models.Subject).filter(models.Subject.id == subject_id).first()
    if not subject or not subject.moodle_course_id:
        raise HTTPException(status_code=400, detail="Subject not found or not linked to a Moodle course")
    
    token = moodle.get_admin_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not connect to Moodle")
    
    return moodle.get_moodle_assignments(subject.moodle_course_id, token)

@app.get("/teacher/groups", response_model=List[schemas.GroupResponse], tags=["Teacher: Groups"])
def list_teacher_groups(db: Session = Depends(get_db),
                        teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    return teacher.teaching_groups

@app.get("/teacher/groups/{group_id}/tests", response_model=List[schemas.TestAssignmentResponse], tags=["Teacher: Groups"])
def list_group_assignments(group_id: int, db: Session = Depends(get_db),
                            teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    # Check if teacher is assigned to this group
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    
    if teacher not in group.teachers:
        raise HTTPException(status_code=403, detail="You are not assigned to this group")
    
    return group.assignments


@app.post("/teacher/tests", response_model=schemas.TestResponse, tags=["Teacher: Tests"])
def create_test(test: schemas.TestCreate, db: Session = Depends(get_db),
                teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    new_test = models.Test(**test.dict(), created_by=teacher.id)
    db.add(new_test)
    db.commit()
    db.refresh(new_test)
    return new_test

@app.get("/teacher/tests", response_model=List[schemas.TestResponse], tags=["Teacher: Tests"])
def list_tests(subject_id: Optional[int] = None, db: Session = Depends(get_db),
               teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    query = db.query(models.Test).filter(models.Test.created_by == teacher.id)
    if subject_id:
        query = query.filter(models.Test.subject_id == subject_id)
    return query.all()

@app.get("/teacher/tests/{test_id}", response_model=schemas.TestResponse, tags=["Teacher: Tests"])
def get_test(test_id: int, db: Session = Depends(get_db),
             teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    return test

@app.put("/teacher/tests/{test_id}", response_model=schemas.TestResponse, tags=["Teacher: Tests"])
def update_test(test_id: int, test_update: schemas.TestUpdate, db: Session = Depends(get_db),
                teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    db_test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not db_test:
        raise HTTPException(status_code=404, detail="Test not found")
    
    for var, value in test_update.dict(exclude_unset=True).items():
        setattr(db_test, var, value)
    
    db.commit()
    db.refresh(db_test)
    return db_test

@app.delete("/teacher/tests/{test_id}", tags=["Teacher: Tests"])
def delete_test(test_id: int, db: Session = Depends(get_db),
                teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    db_test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not db_test:
        raise HTTPException(status_code=404, detail="Test not found")
    db.delete(db_test)
    db.commit()
    return {"message": "Test deleted"}

@app.post("/teacher/tests/{test_id}/questions", response_model=schemas.QuestionResponse, tags=["Teacher: Questions"])
def add_question(test_id: int, question: schemas.QuestionCreate, db: Session = Depends(get_db),
                 teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    
    new_q = models.Question(
        test_id=test_id,
        question_text=question.question_text,
        score=question.score,
        order_number=question.order_number
    )
    db.add(new_q)
    db.flush() # Get ID
    
    for opt in question.options:
        new_opt = models.QuestionOption(
            question_id=new_q.id,
            option_text=opt.option_text,
            is_correct=opt.is_correct
        )
        db.add(new_opt)
    
    db.commit()
    db.refresh(new_q)
    return new_q

@app.post("/teacher/tests/{test_id}/questions/bulk", response_model=List[schemas.QuestionResponse], tags=["Teacher: Questions"])
def add_questions_bulk(test_id: int, bulk_data: schemas.BulkQuestionCreate, db: Session = Depends(get_db),
                       teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    
    created_questions = []
    for q_data in bulk_data.questions:
        new_q = models.Question(
            test_id=test_id,
            question_text=q_data.question_text,
            score=q_data.score,
            order_number=q_data.order_number
        )
        db.add(new_q)
        db.flush()
        
        for opt in q_data.options:
            new_opt = models.QuestionOption(
                question_id=new_q.id,
                option_text=opt.option_text,
                is_correct=opt.is_correct
            )
            db.add(new_opt)
        
        created_questions.append(new_q)
        
    db.commit()
    for q in created_questions:
        db.refresh(q)
    return created_questions

@app.get("/teacher/tests/{test_id}/questions", response_model=List[schemas.QuestionResponse], tags=["Teacher: Questions"])
def list_questions(test_id: int, db: Session = Depends(get_db),
                   teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    test = db.query(models.Test).filter(models.Test.id == test_id, models.Test.created_by == teacher.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    return test.questions

@app.put("/teacher/questions/{question_id}", response_model=schemas.QuestionResponse, tags=["Teacher: Questions"])
def update_question(question_id: int, question_update: schemas.QuestionUpdate, db: Session = Depends(get_db),
                    teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    db_q = db.query(models.Question).filter(models.Question.id == question_id).first()
    if not db_q:
        raise HTTPException(status_code=404, detail="Question not found")
    
    # Check if teacher owns the test
    if db_q.test.created_by != teacher.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = question_update.dict(exclude_unset=True)
    options_data = update_data.pop("options", None)
    
    for var, value in update_data.items():
        setattr(db_q, var, value)
    
    if options_data is not None:
        # Simple strategy: delete and recreate options
        db.query(models.QuestionOption).filter(models.QuestionOption.question_id == question_id).delete()
        for opt in options_data:
            new_opt = models.QuestionOption(question_id=question_id, **opt)
            db.add(new_opt)
            
    db.commit()
    db.refresh(db_q)
    return db_q

@app.delete("/teacher/questions/{question_id}", tags=["Teacher: Questions"])
def delete_question(question_id: int, db: Session = Depends(get_db),
                    teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    db_q = db.query(models.Question).filter(models.Question.id == question_id).first()
    if not db_q:
        raise HTTPException(status_code=404, detail="Question not found")
    
    if db_q.test.created_by != teacher.id:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    db.delete(db_q)
    db.commit()
    return {"message": "Question deleted"}
@app.post("/teacher/assignments", response_model=schemas.TestAssignmentResponse, tags=["Teacher: Assignments"])
def assign_test(assignment: schemas.TestAssignmentCreate, db: Session = Depends(get_db),
                teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    new_assignment = models.TestAssignment(**assignment.dict())
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)
    return new_assignment

@app.get("/teacher/assignments", response_model=List[schemas.TestAssignmentResponse], tags=["Teacher: Assignments"])
def list_my_assignments(db: Session = Depends(get_db),
                        teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    # Returns assignments for all groups this teacher is assigned to
    group_ids = [g.id for g in teacher.teaching_groups]
    return db.query(models.TestAssignment).filter(models.TestAssignment.group_id.in_(group_ids)).all()

@app.delete("/teacher/assignments/{assignment_id}", tags=["Teacher: Assignments"])
def delete_assignment(assignment_id: int, db: Session = Depends(get_db),
                      teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Check if teacher is assigned to the group of this assignment
    group_ids = [g.id for g in teacher.teaching_groups]
    if assignment.group_id not in group_ids:
        raise HTTPException(status_code=403, detail="You are not authorized to delete this assignment")
    
    db.delete(assignment)
    db.commit()
    return {"message": "Assignment deleted"}

# --- Student: Test Solving ---
@app.get("/student/my-groups", response_model=List[schemas.GroupResponse], tags=["Student: Tests"])
def get_my_groups(student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    return student.groups

@app.get("/student/assignments", response_model=List[schemas.TestAssignmentResponse], tags=["Student: Assignments"])
def list_student_assignments(db: Session = Depends(get_db),
                             student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    # Find assignments for groups the student belongs to
    group_ids = [g.id for g in student.groups]
    assignments = db.query(models.TestAssignment).filter(
        models.TestAssignment.group_id.in_(group_ids)
    ).all()
    return assignments

@app.get("/student/assignments/{assignment_id}", response_model=schemas.StudentAssignmentFull, tags=["Student: Assignments"])
def get_student_assignment_details(assignment_id: int, db: Session = Depends(get_db),
                                   student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    # Check if assignment is assigned to student's groups
    group_ids = [g.id for g in student.groups]
    assignment = db.query(models.TestAssignment).filter(
        models.TestAssignment.id == assignment_id,
        models.TestAssignment.group_id.in_(group_ids)
    ).first()
    
    if not assignment:
        raise HTTPException(status_code=403, detail="Assignment not found or not assigned to you")
    
    return assignment

@app.get("/student/assignments/{assignment_id}/remaining-attempts", response_model=schemas.RemainingAttemptsResponse, tags=["Student: Attempts"])
def get_remaining_attempts(assignment_id: int, db: Session = Depends(get_db),
                           student: models.User = Depends(auth.get_current_user)):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
        
    used_attempts = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.student_id == student.id,
        models.StudentAttempt.assignment_id == assignment_id
    ).count()
    
    return {
        "assignment_id": assignment_id,
        "max_attempts": assignment.max_attempts,
        "used_attempts": used_attempts,
        "remaining_attempts": max(0, assignment.max_attempts - used_attempts)
    }

@app.post("/student/assignments/{assignment_id}/start", response_model=schemas.AttemptResponse, tags=["Student: Attempts"])
def start_assignment_test(assignment_id: int, db: Session = Depends(get_db),
                          student: models.User = Depends(auth.get_current_user)):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Check if student is in the group
    group_ids = [g.id for g in student.groups]
    if assignment.group_id not in group_ids:
        raise HTTPException(status_code=403, detail="Not assigned to your group")
    
    # Check if test is active
    now = datetime.utcnow()
    if assignment.start_time > now:
        raise HTTPException(status_code=400, detail="Test has not started yet")
    if assignment.end_time < now:
        raise HTTPException(status_code=400, detail="Test has already ended")

    # Existing attempt check
    existing = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.student_id == student.id,
        models.StudentAttempt.assignment_id == assignment_id,
        models.StudentAttempt.status == AttemptStatus.IN_PROGRESS
    ).first()
    
    if existing:
        return existing
        
    # Check max attempts
    used_attempts = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.student_id == student.id,
        models.StudentAttempt.assignment_id == assignment_id
    ).count()
    
    if used_attempts >= assignment.max_attempts:
        raise HTTPException(status_code=400, detail=f"Sizga berilgan urinishlar soni tugagan ({assignment.max_attempts}/{assignment.max_attempts})")
    
    # Create new attempt
    new_attempt = models.StudentAttempt(
        student_id=student.id,
        assignment_id=assignment_id,
        status=AttemptStatus.IN_PROGRESS
    )
    db.add(new_attempt)
    db.commit()
    db.refresh(new_attempt)
    return new_attempt

@app.get("/student/attempts", response_model=List[schemas.AttemptResponse], tags=["Student: Attempts"])
def list_my_attempts(db: Session = Depends(get_db),
                     student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    return db.query(models.StudentAttempt).filter(models.StudentAttempt.student_id == student.id).all()

@app.get("/student/synced-assignments", response_model=List[schemas.StudentSyncedAssignmentResponse], tags=["Student: Assignments"])
def get_student_synced_assignments(db: Session = Depends(get_db),
                                    student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    # Find all attempts by this student that have been synced
    synced_attempts = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.student_id == student.id,
        models.StudentAttempt.is_synced == True
    ).all()
    
    results = []
    for att in synced_attempts:
        results.append({
            "assignment_id": att.assignment_id,
            "assignment_name": att.assignment.name,
            "test_title": att.assignment.test.title,
            "synced_attempt": att
        })
        
    return results


@app.get("/student/attempts/{attempt_id}", response_model=schemas.AttemptResponse, tags=["Student: Attempts"])
def get_attempt_details(attempt_id: int, db: Session = Depends(get_db),
                        student: models.User = Depends(auth.check_role([UserRole.STUDENT]))):
    attempt = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.id == attempt_id, 
        models.StudentAttempt.student_id == student.id
    ).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    return attempt

@app.post("/student/attempts/{attempt_id}/submit", response_model=schemas.AttemptResponse, tags=["Student: Attempts"])
def submit_test(attempt_id: int, submission: schemas.AttemptSubmit, db: Session = Depends(get_db),
                student: models.User = Depends(auth.get_current_user)):
    attempt = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.id == attempt_id, 
        models.StudentAttempt.student_id == student.id
    ).first()
    
    if not attempt or attempt.status != AttemptStatus.IN_PROGRESS:
        raise HTTPException(status_code=400, detail="Invalid attempt")
    
    earned_score = 0.0
    # Get all questions of the test to calculate max possible score
    test_questions = attempt.assignment.test.questions
    max_possible_score = sum(q.score for q in test_questions)

    for ans in submission.answers:
        question = next((q for q in test_questions if q.id == ans.question_id), None)
        if not question:
            continue
            
        correct_opt = db.query(models.QuestionOption).filter(
            models.QuestionOption.question_id == ans.question_id,
            models.QuestionOption.is_correct == True
        ).first()
        
        is_correct = correct_opt and correct_opt.id == ans.selected_option_id
        if is_correct:
            earned_score += question.score
            
        db_answer = models.StudentAnswer(
            attempt_id=attempt_id,
            question_id=ans.question_id,
            selected_option_id=ans.selected_option_id,
            is_correct=is_correct
        )
        db.add(db_answer)
        
    if max_possible_score > 0:
        attempt.total_score = round((earned_score / max_possible_score) * 100, 2)
    else:
        attempt.total_score = 0.0
        
    attempt.status = AttemptStatus.SUBMITTED
    attempt.submitted_at = datetime.utcnow()
    
    db.commit()
    db.refresh(attempt)
    return attempt

# --- Results & Sync ---
@app.get("/teacher/results", response_model=List[schemas.TeacherAttemptResponse], tags=["Teacher: Results & Sync"])
def get_all_results(assignment_id: Optional[int] = None, db: Session = Depends(get_db),
                    teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    # Get all assignments for this teacher
    teacher_group_ids = [g.id for g in teacher.teaching_groups]
    query = db.query(models.StudentAttempt).join(models.TestAssignment).filter(
        (models.TestAssignment.group_id.in_(teacher_group_ids)) | (models.StudentAttempt.test_id.in_([t.id for t in teacher.created_tests]))
    )
    
    if assignment_id:
        query = query.filter(models.StudentAttempt.assignment_id == assignment_id)
        
    return query.all()

@app.get("/teacher/assignments/{assignment_id}/results", response_model=List[schemas.TeacherAttemptResponse], tags=["Teacher: Results & Sync"])
def get_assignment_results(assignment_id: int, 
                           filter_mode: str = Query("all", enum=["all", "best", "first", "last"]),
                           db: Session = Depends(get_db),
                           teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Check if teacher owns the test or is in the group
    if assignment.test.created_by != teacher.id and teacher not in assignment.group.teachers:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    attempts = assignment.attempts
    
    if filter_mode == "all":
        return attempts
        
    # Process attempts by student
    student_attempts = {}
    for att in attempts:
        if att.student_id not in student_attempts:
            student_attempts[att.student_id] = []
        student_attempts[att.student_id].append(att)
        
    results = []
    for student_id, atts in student_attempts.items():
        if filter_mode == "best":
            # Best score, then earliest if scores are equal
            best = max(atts, key=lambda x: (x.total_score, -x.started_at.timestamp()))
            results.append(best)
        elif filter_mode == "first":
            first = min(atts, key=lambda x: x.started_at)
            results.append(first)
        elif filter_mode == "last":
            last = max(atts, key=lambda x: x.started_at)
            results.append(last)
            
    return results

@app.get("/teacher/assignments/{assignment_id}/results/export", tags=["Teacher: Results & Sync"])
def export_results_csv(assignment_id: int, 
                       filter_mode: str = Query("all", enum=["all", "best", "first", "last"]),
                       db: Session = Depends(get_db),
                       teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Check authorization
    if assignment.test.created_by != teacher.id and teacher not in assignment.group.teachers:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Get all submitted attempts
    all_attempts = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.assignment_id == assignment_id,
        models.StudentAttempt.status.in_([models.AttemptStatus.SUBMITTED, models.AttemptStatus.AUTO_SUBMITTED])
    ).all()
    
    # Select attempts based on filter_mode
    if filter_mode == "all":
        attempts_to_export = all_attempts
    else:
        student_attempts = {}
        for att in all_attempts:
            if att.student_id not in student_attempts:
                student_attempts[att.student_id] = []
            student_attempts[att.student_id].append(att)
            
        attempts_to_export = []
        for student_id, atts in student_attempts.items():
            if filter_mode == "best":
                selected = max(atts, key=lambda x: (x.total_score, -x.started_at.timestamp()))
                attempts_to_export.append(selected)
            elif filter_mode == "first":
                selected = min(atts, key=lambda x: x.started_at)
                attempts_to_export.append(selected)
            elif filter_mode == "last":
                selected = max(atts, key=lambda x: x.started_at)
                attempts_to_export.append(selected)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Full Name", "Email", "Student Code", "Assignment Name", "Test Title", "Group", "Score", "Status", "Synced", "Submitted At"])
    
    for att in attempts_to_export:
        writer.writerow([
            att.student.id,
            att.student.full_name,
            att.student.email,
            att.student.student_code or "N/A",
            assignment.name or "N/A",
            assignment.test.title,
            assignment.group.name,
            att.total_score,
            att.status,
            "Yes" if att.is_synced else "No",
            att.submitted_at.strftime('%Y-%m-%d %H:%M:%S') if att.submitted_at else "N/A"
        ])
    
    output.seek(0)
    display_name = (assignment.name or assignment.test.title).replace(' ', '_')
    filename = f"results_{display_name}_{assignment.group.name}_{filter_mode}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )



@app.post("/teacher/sync-moodle/{attempt_id}", tags=["Teacher: Results & Sync"])
def sync_to_moodle(attempt_id: int, db: Session = Depends(get_db),
                   teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    attempt = db.query(models.StudentAttempt).filter(models.StudentAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    
    assignment = attempt.assignment
    student = attempt.student
    
    if not assignment or not assignment.moodle_assignment_id:
        raise HTTPException(status_code=400, detail="Assignment not linked to Moodle assignment")
    if not student.moodle_user_id:
        raise HTTPException(status_code=400, detail="Student not mapped to Moodle")
        
    token = moodle.get_admin_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not connect to Moodle")
    
    success = moodle.save_moodle_grade(
        assignment.moodle_assignment_id, 
        student.moodle_user_id, 
        attempt.total_score, 
        token
    )
    
    if success:
        attempt.is_synced = True
        
    sync_log = models.MoodleSyncLog(
        student_id=student.id,
        assignment_id=attempt.assignment_id,
        sync_status=models.SyncStatus.SUCCESS if success else models.SyncStatus.FAILED,
        failure_reason=None if success else "Moodle API error"
    )
    db.add(sync_log)
    db.commit()
    
    if not success:
        raise HTTPException(status_code=500, detail="Moodle sync failed")
        
    return {"message": "Synced to Moodle", "status": "SUCCESS"}

@app.post("/teacher/assignments/{assignment_id}/sync-moodle-all", tags=["Teacher: Results & Sync"])
def sync_all_to_moodle(assignment_id: int, 
                       filter_mode: str = Query("best", enum=["best", "first", "last"]),
                       db: Session = Depends(get_db),
                       teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
        
    if not assignment.moodle_assignment_id:
        raise HTTPException(status_code=400, detail="Assignment not linked to Moodle")
    
    # Check if teacher owns the test or is in the group
    if assignment.test.created_by != teacher.id and teacher not in assignment.group.teachers:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    token = moodle.get_admin_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not connect to Moodle")
    
    # Verify the subject has a moodle_course_id
    moodle_course_id = assignment.test.subject.moodle_course_id
    if not moodle_course_id:
        raise HTTPException(status_code=400, detail="Subject not linked to a Moodle course")

    # Fetch enrolled users in the Moodle course to verify student existence
    moodle_users = moodle.get_moodle_enrolled_users(moodle_course_id, token)
    enrolled_moodle_user_ids = {u.get("id") for u in moodle_users}
    
    # Get all submitted attempts for this assignment
    all_attempts = db.query(models.StudentAttempt).filter(
        models.StudentAttempt.assignment_id == assignment_id,
        models.StudentAttempt.status.in_([models.AttemptStatus.SUBMITTED, models.AttemptStatus.AUTO_SUBMITTED])
    ).all()
    
    if not all_attempts:
        return {"message": "No submitted attempts found for this assignment", "details": {"success": 0, "failed": 0}}

    # Group attempts by student
    student_attempts = {}
    for att in all_attempts:
        if att.student_id not in student_attempts:
            student_attempts[att.student_id] = []
        student_attempts[att.student_id].append(att)
        
    # Select attempts based on filter_mode
    attempts_to_sync = []
    for student_id, atts in student_attempts.items():
        if filter_mode == "best":
            # Best score, then earliest if scores are equal
            selected = max(atts, key=lambda x: (x.total_score, -x.started_at.timestamp()))
            attempts_to_sync.append(selected)
        elif filter_mode == "first":
            selected = min(atts, key=lambda x: x.started_at)
            attempts_to_sync.append(selected)
        elif filter_mode == "last":
            selected = max(atts, key=lambda x: x.started_at)
            attempts_to_sync.append(selected)
    
    results = {"success": 0, "failed": 0, "not_enrolled_in_moodle": 0}
    for att in attempts_to_sync:
        moodle_user_id = att.student.moodle_user_id
        
        if not moodle_user_id:
            results["failed"] += 1
            continue

        # Skip if student is not enrolled in the Moodle course
        if moodle_user_id not in enrolled_moodle_user_ids:
            results["not_enrolled_in_moodle"] += 1
            continue

        success = moodle.save_moodle_grade(
            assignment.moodle_assignment_id,
            moodle_user_id,
            att.total_score,
            token
        )
        
        if success:
            results["success"] += 1
            att.is_synced = True
        else:
            results["failed"] += 1
        
        sync_log = models.MoodleSyncLog(
            student_id=att.student_id,
            assignment_id=assignment_id,
            sync_status=models.SyncStatus.SUCCESS if success else models.SyncStatus.FAILED
        )
        db.add(sync_log)
    
    if results["success"] > 0:
        assignment.is_synced = True
        
    db.commit()
    return {"message": f"Sync completed using {filter_mode} attempt per student", "details": results}


@app.get("/teacher/assignments/{assignment_id}/sync-status", response_model=schemas.SyncStatusResponse, tags=["Teacher: Results & Sync"])
def get_assignment_sync_status(assignment_id: int, db: Session = Depends(get_db),
                               teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    assignment = db.query(models.TestAssignment).filter(models.TestAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Check authorization
    if assignment.test.created_by != teacher.id and teacher not in assignment.group.teachers:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Get all students in the group
    students = assignment.group.students
    total_students = len(students)
    
    # Get sync logs for this assignment
    logs = db.query(models.MoodleSyncLog).filter(models.MoodleSyncLog.assignment_id == assignment_id).all()
    
    # Identify unique students who have been successfully synced
    synced_students = {log.student_id for log in logs if log.sync_status == models.SyncStatus.SUCCESS}
    # Identify unique students who failed (and haven't succeeded yet)
    failed_students = {log.student_id for log in logs if log.sync_status == models.SyncStatus.FAILED}
    failed_only = failed_students - synced_students
    
    synced_count = len(synced_students)
    failed_count = len(failed_only)
    not_synced_count = max(0, total_students - synced_count - failed_count)
    
    return {
        "assignment_id": assignment_id,
        "total_students": total_students,
        "synced_count": synced_count,
        "failed_count": failed_count,
        "not_synced_count": not_synced_count,
        "logs": logs
    }

@app.get("/teacher/synced-assignments", response_model=List[schemas.TeacherSyncedAssignmentResponse], tags=["Teacher: Results & Sync"])
def get_teacher_synced_assignments(db: Session = Depends(get_db),
                                    teacher: models.User = Depends(auth.check_role([UserRole.TEACHER]))):
    # Find all assignments where at least one attempt has been synced
    # and the teacher is authorized (creator of test or teacher of group)
    teacher_group_ids = [g.id for g in teacher.teaching_groups]
    teacher_test_ids = [t.id for t in teacher.created_tests]
    
    assignments = db.query(models.TestAssignment).filter(
        ((models.TestAssignment.group_id.in_(teacher_group_ids)) | (models.TestAssignment.test_id.in_(teacher_test_ids))),
        models.TestAssignment.is_synced == True
    ).all()
    
    results = []
    for assignment in assignments:
        synced_attempts = [att for att in assignment.attempts if att.is_synced]
        if not synced_attempts:
            continue
            
        passed_count = sum(1 for att in synced_attempts if att.total_score >= assignment.passing_score)
        failed_count = len(synced_attempts) - passed_count
        
        attempt_infos = []
        for att in synced_attempts:
            attempt_infos.append({
                "attempt_id": att.id,
                "student_name": att.student.full_name,
                "student_email": att.student.email,
                "score": att.total_score,
                "is_passed": att.total_score >= assignment.passing_score,
                "submitted_at": att.submitted_at
            })
            
        results.append({
            "assignment_id": assignment.id,
            "assignment_name": assignment.name,
            "test_title": assignment.test.title,
            "group_name": assignment.group.name,
            "total_synced": len(synced_attempts),
            "passed_count": passed_count,
            "failed_count": failed_count,
            "synced_attempts": attempt_infos
        })
        
    return results




