import os

from payment_recovery.db import SessionLocal, init_db
from payment_recovery.seed import seed_database

if __name__ == "__main__":
    init_db()
    session = SessionLocal()
    try:
        count = seed_database(session, int(os.getenv("PAYMENT_SEED_COUNT", "50000")))
        print(f"SEEDED_PAYMENTS={count}")
    finally:
        session.close()
