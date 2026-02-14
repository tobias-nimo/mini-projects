import sqlite3
import pandas as pd

# connect to db
db = sqlite3.connect("books.db")

# read data from SQL to pandas dataframe
sql_query = """
			SELECT *
			FROM books;
			"""

data = pd.read_sql_query(sql_query, db)
print(data.head())

# insert new row to the db
new_row = {"id": "12", "author": "P.G Wodehouse", "title": "Luck of the Badkins", "price": "6.49"}

data = data.append(new_row, ignore_index=True)
print(data)

data.to_sql("books", db, if_exists="replace", index=False)

db.close()