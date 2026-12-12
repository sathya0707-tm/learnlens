
from database.db import get_db_connection

try:
    connection = get_db_connection()

    if connection.is_connected():
        print("Successfully connected to MySQL!")

        cursor = connection.cursor()

        cursor.execute("SHOW TABLES")

        tables = cursor.fetchall()

        print("\nLearnLens Database Tables:")

        for table in tables:
            print(table[0])

        cursor.close()
        connection.close()

except Exception as e:
    print("Database connection failed!")
    print("Error:", e)
