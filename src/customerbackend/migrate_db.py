from sqlalchemy import create_engine, text
from .core.config import settings
from .models import Base

engine = create_engine(settings.DATABASE_URL)

print("Creating all tables...")
Base.metadata.create_all(bind=engine)
print("Tables created!")

print("Done!")
