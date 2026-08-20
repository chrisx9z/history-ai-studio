from sqlmodel import SQLModel, create_engine, Session
from app.config import settings

settings.ensure_dirs()
engine = create_engine(f"sqlite:///{settings.db_path}", echo=False)

def init_db() -> None:
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session
