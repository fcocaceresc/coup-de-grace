import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    MONGO_URI = os.getenv("MONGO_URI")
    MONGO_DATABASE = os.getenv("MONGO_DATABASE")
    NEO4J_URI = os.getenv("NEO4J_URI")
    NEO4J_DATABASE = os.getenv("NEO4J_DATABASE")
