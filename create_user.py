import sqlite3

conn = sqlite3.connect("users.db")
c = conn.cursor()

# Create table
c.execute("""
CREATE TABLE IF NOT EXISTS users(
username TEXT,
password TEXT
)
""")

# Insert a user
c.execute("INSERT INTO users VALUES('admin','1234')")

conn.commit()
conn.close()

print("User created successfully!")