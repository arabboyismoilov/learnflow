import requests
import os
from typing import List, Optional
from dotenv import load_dotenv

load_dotenv()

MOODLE_BASE_URL = os.getenv("MOODLE_BASE_URL", "http://localhost:8084")

def get_admin_token() -> Optional[str]:
    """Retrieves the admin token using provided credentials."""
    url = f"{MOODLE_BASE_URL}/login/token.php"
    params = {
        "username": "admin",
        "password": "admin123",
        "service": "moodle_mobile_app"
    }
    try:
        response = requests.post(url, data=params)
        response.raise_for_status()
        data = response.json()
        return data.get("token")
    except Exception as e:
        print(f"Error getting Moodle token: {e}")
        return None

def get_moodle_courses(token: str) -> List[dict]:
    """Fetches all courses from Moodle."""
    url = f"{MOODLE_BASE_URL}/webservice/rest/server.php"
    params = {
        "wstoken": token,
        "wsfunction": "core_course_get_courses",
        "moodlewsrestformat": "json"
    }
    try:
        response = requests.post(url, data=params)
        response.raise_for_status()
        data = response.json()
        
        courses = []
        for course in data:
            # We only want ID and Fullname as requested
            courses.append({
                "moodle_course_id": course.get("id"),
                "moodle_course_name": course.get("fullname")
            })
        return courses
    except Exception as e:
        print(f"Error fetching Moodle courses: {e}")
        return []

def get_moodle_enrolled_users(course_id: int, token: str) -> List[dict]:
    """Fetches all enrolled users for a course from Moodle."""
    url = f"{MOODLE_BASE_URL}/webservice/rest/server.php"
    params = {
        "wstoken": token,
        "wsfunction": "core_enrol_get_enrolled_users",
        "moodlewsrestformat": "json",
        "courseid": course_id
    }
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        return data
    except Exception as e:
        print(f"Error fetching enrolled users for course {course_id}: {e}")
        return []

def get_all_moodle_users(token: str, role_shortname: Optional[str] = None) -> List[dict]:
    """Iterates through all courses and collects unique users, optionally filtered by role shortname."""
    courses = get_moodle_courses(token)
    all_users = {}
    
    for course in courses:
        course_id = course["moodle_course_id"]
        if course_id == 1:
            continue
            
        users = get_moodle_enrolled_users(course_id, token)
        for user in users:
            # print('userstart', user.get('id'), user['roles'])

            roles = user.get("roles", [])

            # print('userend', user.get('id'), user['roles'])

            
            # Check for role filter if provided
            if role_shortname:
                has_role = any(role.get("shortname") == role_shortname for role in roles)
                if not has_role:
                    continue
            
            user_id = user.get("id")
            if user_id not in all_users:
                # print('user', user['roles'])
                # Extract role shortnames
                role_names = [r.get("shortname") for r in roles]
                all_users[user_id] = {
                    "moodle_user_id": user_id,
                    "fullname": user.get("fullname"),
                    "email": user.get("email"),
                    "role": ", ".join(role_names) if role_names else "unknown"
                }
    
    return list(all_users.values())

def get_moodle_assignments(course_id: int, token: str) -> List[dict]:
    """Fetches all assignments for a course from Moodle."""
    url = f"{MOODLE_BASE_URL}/webservice/rest/server.php"
    params = {
        "wstoken": token,
        "wsfunction": "mod_assign_get_assignments",
        "moodlewsrestformat": "json",
        "courseids[0]": course_id
    }
    try:
        response = requests.post(url, data=params)
        response.raise_for_status()
        data = response.json()
        
        assignments = []
        for course in data.get("courses", []):
            if course.get("id") == course_id:
                for assign in course.get("assignments", []):
                    assignments.append({
                        "moodle_assignment_id": assign.get("id"),
                        "moodle_assignment_name": assign.get("name")
                    })
        return assignments
    except Exception as e:
        print(f"Error fetching Moodle assignments: {e}")
        return []

def save_moodle_grade(assignment_id: int, user_id: int, grade: float, token: str) -> bool:
    """Saves a student's grade for an assignment in Moodle."""
    url = f"{MOODLE_BASE_URL}/webservice/rest/server.php"
    params = {
        "wstoken": token,
        "wsfunction": "mod_assign_save_grade",
        "moodlewsrestformat": "json",
        "assignmentid": assignment_id,
        "userid": user_id,
        "grade": grade,
        "attemptnumber": -1,
        "addattempt": 0,
        "workflowstate": "graded",
        "applytoall": 0
    }
    try:
        response = requests.post(url, data=params)
        response.raise_for_status()
        # Moodle returns null/empty on success for this specific function sometimes,
        # or a JSON depending on version. We check for errors in the response.
        data = response.json()
        if data is None or "exception" not in data:
            return True
        return False
    except Exception as e:
        print(f"Error saving Moodle grade: {e}")
        return False
