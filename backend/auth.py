import hashlib
import hmac
import os
import secrets
import time

import jwt
import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field

from db import run

SECRET = os.environ["JWT_SECRET"]
router = APIRouter(prefix="/api")
bearer = HTTPBearer()


class Login(BaseModel):
    email: str
    password: str


class Signup(Login):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6)
    name: str = Field(min_length=1)


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000).hex()


def reply(user_id, email, name, role):
    token = jwt.encode({"sub": str(user_id), "exp": int(time.time()) + 86400}, SECRET, algorithm="HS256")
    return {"token": token, "user": {"id": user_id, "email": email, "name": name, "role": role}}


@router.post("/auth/signup")
def signup(data: Signup):
    salt = secrets.token_hex(16)
    stored = salt + ":" + hash_password(data.password, salt)
    email = data.email.lower()
    try:
        row = run("INSERT INTO users (email, name, password) VALUES (%s, %s, %s) RETURNING id, role",
                  (email, data.name, stored)).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Email already registered")
    return reply(row[0], email, data.name, row[1])


@router.post("/auth/login")
def login(data: Login):
    row = run("SELECT id, email, name, role, password FROM users WHERE email = %s",
              (data.email.lower(),)).fetchone()
    if row:
        salt, saved = row[4].split(":")
        if hmac.compare_digest(saved, hash_password(data.password, salt)):
            return reply(*row[:4])
    raise HTTPException(401, "Wrong email or password")


def current_user(cred=Depends(bearer)):
    try:
        user_id = int(jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])["sub"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")
    row = run("SELECT id, email, name, role FROM users WHERE id = %s", (user_id,)).fetchone()
    if not row:
        raise HTTPException(401, "User not found")
    return dict(zip(("id", "email", "name", "role"), row))


def require_admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin only")
    return user


@router.get("/me")
def me(user=Depends(current_user)):
    return user

def seed_admin():
    """Create or promote the admin account from ADMIN_EMAIL / ADMIN_PASSWORD (set as environment variables)."""
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        return
    salt = secrets.token_hex(16)
    stored = salt + ":" + hash_password(password, salt)
    run("INSERT INTO users (email, name, password, role) VALUES (%s, 'Admin', %s, 'admin') "
        "ON CONFLICT (email) DO UPDATE SET role = 'admin', password = EXCLUDED.password",
        (email.lower(), stored))