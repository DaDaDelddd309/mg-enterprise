"""看 coverage db."""
import sqlite3
conn = sqlite3.connect('.coverage')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cur.fetchall()
print('tables:', tables)
cur.execute("SELECT count(*) FROM file")
print('files:', cur.fetchone())
cur.execute("PRAGMA table_info(file)")
print('file cols:', cur.fetchall())
cur.execute("SELECT path FROM file WHERE path LIKE '%w1%' OR path LIKE '%skeleton%' OR path LIKE '%_fmg%'")
w_paths = cur.fetchall()
print(f'w*/skeleton/_fmg files: {len(w_paths)}')
for r in w_paths[:20]:
    print(' ', r[0])