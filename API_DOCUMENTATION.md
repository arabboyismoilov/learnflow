# Online Assessment System - Backend API Documentation

Welcome to the Online Assessment System API. This backend is built with FastAPI, SQLAlchemy, and SQLite, featuring a robust role-based access control system and Moodle Gradebook integration.

## Base URL
- **Local Development**: `http://127.0.0.1:8000`
- **Interactive Documentation**: `http://127.0.0.1:8000/docs` (Swagger UI)

---

## 1. Authentication
The API uses **JWT (JSON Web Tokens)** for authentication.

### Login Flow
1. Send a `POST` request to `/auth/login` with your `email` and `password`.
2. The response will contain an `access_token`.
3. For all subsequent protected requests, include the token in the headers:
   `Authorization: Bearer <your_token>`

### User Profile
- Use `GET /auth/me` to get the current logged-in user's details and role.

---

## 2. Roles & Permissions
There are three user roles:
- **`ADMIN`**: Manages users, academic groups, and system settings.
- **`TEACHER`**: Manages subjects, tests, questions, and syncs grades to Moodle.
- **`STUDENT`**: Can view assigned tests, solve them, and view their own results.

---

## 3. Core Workflows

### 🛡️ Admin Workflow
1. **User Management**: Create Teachers and Students (`POST /admin/users`).
2. **Moodle Mapping**: When creating/updating a student, set their `moodle_user_id` to enable sync.
3. **Group Management**: Create academic groups (`POST /admin/groups`) and add students to them (`POST /admin/groups/{id}/students/{id}`).

### 🎓 Teacher Workflow
1. **Subject Linking**: Create a subject and link it to a Moodle course by setting `moodle_course_id`.
2. **Test Creation**: Create a test under a subject.
3. **Question Bank**: Add MCQ questions to a test (`POST /teacher/tests/{id}/questions`).
4. **Assignment**: Assign a test to a group with a start time, end time, and deadline (`POST /teacher/assignments`).
5. **Moodle Integration**: 
   - Fetch available Moodle assignments for a subject: `GET /teacher/subjects/{id}/moodle-assignments`.
   - Update a Test with a `moodle_assignment_id`.
6. **Syncing**: After students submit, use the sync endpoints in the `Results & Sync` category to push grades to Moodle.

### 📝 Student Workflow
1. **My Groups**: View which groups you belong to: `GET /student/my-groups`.
2. **Available Tests**: View tests currently open for solving: `GET /student/available-tests`.
3. **Solving**:
   - Get test questions: `GET /student/tests/{id}`.
   - Start an attempt: `POST /student/tests/{id}/start`.
   - Submit answers: `POST /student/attempts/{id}/submit`.
4. **Results**: View submission history and breakdowns: `GET /student/attempts`.

---

## 4. Error Handling
The API returns standard HTTP status codes:
- `200/201`: Success
- `400`: Bad Request (Validation error or logical error)
- `401`: Unauthorized (Missing or invalid token)
- `403`: Forbidden (Insufficient permissions for role)
- `404`: Not Found

---

## 5. Moodle Gradebook Integration
The system is designed to sync grades automatically to Moodle Assignment activities. 
- **Mapping**: `student_code` / `email` in our system should align with the Moodle user if possible, but the `moodle_user_id` field is the primary key for syncing.
- **Grade Format**: Grades are synced as floats (0.0 to 100.0).
