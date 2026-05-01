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
        print("Starting MoodleSyncLog migration...")

        # 1. Drop the old table
        # We drop it because the schema is changing and it's simpler than 
        # a complex ALTER TABLE with data migration for this specific logging table.
        print("Dropping old moodle_sync_logs table...")
        cursor.execute("DROP TABLE IF EXISTS moodle_sync_logs")

        # 2. Recreate the table with assignment_id
        print("Creating new moodle_sync_logs table with assignment_id...")
        cursor.execute("""
            CREATE TABLE moodle_sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                assignment_id INTEGER,
                sync_status VARCHAR(10), 
                synced_at DATETIME,
                failure_reason VARCHAR,
                FOREIGN KEY(student_id) REFERENCES users (id),
                FOREIGN KEY(assignment_id) REFERENCES test_assignments (id)
            )
        """)

        cursor.execute("CREATE INDEX ix_moodle_sync_logs_id ON moodle_sync_logs (id)")

        conn.commit()
        print("Migration completed successfully.")

    except Exception as e:
        conn.rollback()
        print(f"Migration failed: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
