from sqlalchemy import create_engine
from .models import Base
from .core.config import settings

engine = create_engine(settings.DATABASE_URL)

print("Dropping all tables...")
Base.metadata.drop_all(bind=engine)

print("Creating all tables...")
Base.metadata.create_all(bind=engine)

print("Database reset successfully!")

