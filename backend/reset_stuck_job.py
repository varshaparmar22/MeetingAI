"""
Reset a RUNNING/stuck job and its associated meeting back to 'uploaded'
so the background worker will pick it up again.
Run: .\venv\Scripts\python.exe reset_stuck_job.py
"""
import psycopg2

conn = psycopg2.connect(
    host='localhost', port=5433,
    dbname='meetingmind', user='postgres',
    password='MeetingMind2026040822'
)
cur = conn.cursor()

# Find all RUNNING jobs older than 5 minutes
cur.execute("""
    SELECT id, function_name, created_at
    FROM async_jobs
    WHERE status = 'RUNNING'
    AND created_at < NOW() - INTERVAL '5 minutes'
""")
stuck_jobs = cur.fetchall()
print(f"Found {len(stuck_jobs)} stuck RUNNING jobs:")
for j in stuck_jobs:
    print(f"  {j}")

# Reset stuck jobs to PENDING so they will be retried
cur.execute("""
    UPDATE async_jobs
    SET status = 'PENDING', error = 'Reset by admin - was stuck in RUNNING state'
    WHERE status = 'RUNNING'
    AND created_at < NOW() - INTERVAL '5 minutes'
""")
print(f"\nReset {cur.rowcount} jobs to PENDING")

# Reset associated PROCESSING meetings back to 'uploaded'
cur.execute("""
    UPDATE meetings
    SET status = 'uploaded'
    WHERE status = 'PROCESSING'
    OR status = 'processing'
""")
print(f"Reset {cur.rowcount} meetings to 'uploaded'")

conn.commit()
conn.close()
print("\nDone. The worker will now reprocess these meetings.")
