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
        print("Starting StudentAttempt migration...")

        # Add is_synced column to student_attempts
        print("Adding is_synced column to student_attempts...")
        try:
            cursor.execute("ALTER TABLE student_attempts ADD COLUMN is_synced BOOLEAN DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e).lower():
                print("Column is_synced already exists, skipping...")
            else:
                raise e

        conn.commit()
        print("Migration completed successfully.")

    except Exception as e:
        conn.rollback()
        print(f"Migration failed: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
