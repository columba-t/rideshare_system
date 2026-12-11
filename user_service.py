import logging

from sqlalchemy.orm import Session

from app.exceptions import DuplicateError, NotFoundError
from app.kafka_producer import publish_event
from app.models import User
from app.schemas import UserCreate, UserUpdate

logger = logging.getLogger(__name__)


def create_user(db: Session, data: UserCreate) -> User:
    if db.query(User).filter(User.email == data.email).first():
        raise DuplicateError("user with this email already exists")
    user = User(name=data.name, email=data.email)
    db.add(user)
    db.commit()
    db.refresh(user)
    publish_event("user_created", "user", user.id, user_id=user.id, payload={"email": user.email})
    logger.info("User created: id=%s email=%s", user.id, user.email)
    return user


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("user not found")
    return user


def list_users(db: Session, limit: int, offset: int) -> list[User]:
    return db.query(User).order_by(User.id).limit(limit).offset(offset).all()


def update_user(db: Session, user_id: int, data: UserUpdate) -> User:
    user = get_user(db, user_id)
    if data.name is not None:
        user.name = data.name
    if data.email is not None:
        user.email = data.email
    db.commit()
    db.refresh(user)
    publish_event("user_updated", "user", user.id, user_id=user.id, payload={"name": user.name})
    logger.info("User updated: id=%s", user.id)
    return user


def delete_user(db: Session, user_id: int) -> None:
    user = get_user(db, user_id)
    db.delete(user)
    db.commit()
    publish_event("user_deleted", "user", user.id, user_id=user.id, payload={})
    logger.info("User deleted: id=%s", user.id)
