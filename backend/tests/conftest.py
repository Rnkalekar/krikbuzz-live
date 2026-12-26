import os

# The app modules read these at import time. Unit tests never touch the real database.
os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/none")