import os
from mongoengine import connect
from dotenv import load_dotenv
from models.user import User

load_dotenv()
mongo_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/internship_reports")
connect(host=mongo_uri)

print("Connected to MongoDB!")
user_count = User.objects.count()
print(f"Total Users in DB: {user_count}")
