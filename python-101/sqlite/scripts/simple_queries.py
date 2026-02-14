import sqlite3

# connect to db and create cursor
db = sqlite3.connect("books.db")
cur = db.cursor()

# query 1
cur.execute("""
			SELECT * 
			FROM books
			ORDER BY title
			""")

for x in cur.fetchall():
	print(x)

# query 2
cur.execute("""
			SELECT *
			FROM books
			WHERE price > 10
			""")

print("*"*100)
for x in cur.fetchall():
	print(x)

# query 3
cur.execute("""
			SELECT author, title
			FROM books""")

print("*"*100)
print(cur.fetchall())

db.close()