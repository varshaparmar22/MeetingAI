import psycopg2

conn = psycopg2.connect(
    host='localhost', port=5433,
    dbname='meetingmind', user='postgres',
    password='MeetingMind2026040822'
)
cur = conn.cursor()

print("=== MEETINGS (last 5) ===")
cur.execute("SELECT id, status, title, original_filename, created_at FROM meetings ORDER BY created_at DESC LIMIT 5")
for r in cur.fetchall():
    print(r)

print("\n=== ASYNC JOBS (last 5) ===")
cur.execute("SELECT id, status, function_name, error, created_at FROM async_jobs ORDER BY created_at DESC LIMIT 5")
for r in cur.fetchall():
    print(r)

conn.close()
