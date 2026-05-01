import sqlite3
import os

DB_PATH = "sql_app.db"

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Error: Database file {DB_PATH} not found.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        print("Starting migration...")

        # 1. Delete all existing attempts and answers
        print("Deleting existing attempts and answers...")
        cursor.execute("DELETE FROM student_answers")
        cursor.execute("DELETE FROM student_attempts")

        # 2. Refactor student_attempts table
        # Since SQLite doesn't support dropping columns easily, we'll recreate the table
        print("Recreating student_attempts table...")
        
        # Get existing table info to see other columns if any (but we know the schema from models.py)
        # However, to be safe and simple since we are deleting all data:
        cursor.execute("DROP TABLE student_attempts")
        
        cursor.execute("""
            CREATE TABLE student_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                assignment_id INTEGER NOT NULL,
                started_at DATETIME,
                submitted_at DATETIME,
                status VARCHAR(11), -- Enum AttemptStatus
                total_score FLOAT,
                FOREIGN KEY(student_id) REFERENCES users (id),
                FOREIGN KEY(assignment_id) REFERENCES test_assignments (id)
            )
        """)
        
        cursor.execute("CREATE INDEX ix_student_attempts_id ON student_attempts (id)")

        # 3. Add max_attempts to test_assignments
        print("Adding max_attempts column to test_assignments...")
        try:
            cursor.execute("ALTER TABLE test_assignments ADD COLUMN max_attempts INTEGER DEFAULT 1")
        except sqlite3.OperationalError:
            # Column might already exist if they ran it before
            print("Column max_attempts already exists, skipping...")

        # 4. Add passing_score to test_assignments
        print("Adding passing_score column to test_assignments...")
        try:
            cursor.execute("ALTER TABLE test_assignments ADD COLUMN passing_score FLOAT DEFAULT 60.0")
        except sqlite3.OperationalError:
            print("Column passing_score already exists, skipping...")

        conn.commit()
        print("Migration completed successfully.")

    except Exception as e:
        conn.rollback()
        print(f"Migration failed: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
