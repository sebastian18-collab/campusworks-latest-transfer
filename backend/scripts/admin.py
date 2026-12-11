from getpass import getpass
from app.auth import account
from app.schemas import NewUser
from sqlalchemy import select
from app.db import Session, User

if __name__ == "__main__":
    user = NewUser(
        name=input("Administrator name: "),
        email=input("Email: "),
        password=getpass("Password: "),
        role="admin",
    )
    with Session() as s:
        if s.scalar(select(User.id).where(User.role == "admin").limit(1)) is not None:
            raise SystemExit("The administrator already exists.")
        account(s, user, "admin")
