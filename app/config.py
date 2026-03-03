import os
from dotenv import load_dotenv

# Questo comando carica le variabili dal file .env quando sei in locale
load_dotenv() 

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")
    # Ora la stringa di scorta ha una password finta, ma non importa perché
    # Python leggerà quella vera dal file .env!
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "postgresql://utente:password@localhost:5432/airline_db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    STATIC_FOLDER = "static"
    TEMPLATE_FOLDER = "templates"