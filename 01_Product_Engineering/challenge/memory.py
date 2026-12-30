"""Persistent episodic memory for MARA — TC7."""

import json
import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class EpisodicMemory:
    """Store and recall observed investigation episodes."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.initialize()

    def connect(self):
        """Open a database connection."""

        connection = sqlite3.connect(
            self.db_path,
            timeout=10,
        )

        connection.row_factory = sqlite3.Row

        return connection

    def initialize(self):
        """Create the memory table and indexes."""

        with closing(self.connect()) as conn:
            with conn:
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS episodes (
                        episode_id INTEGER PRIMARY KEY,
                        subject_key TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        active INTEGER NOT NULL DEFAULT 1,
                        payload TEXT NOT NULL
                    );

                    CREATE UNIQUE INDEX IF NOT EXISTS
                        idx_active_episode
                    ON episodes(subject_key)
                    WHERE active = 1;
                """)

    @staticmethod
    def subject_key(
        job_name: str,
        abend_code: str,
    ) -> str:
        """Construct a consistent incident lookup key."""

        return (
            f"{job_name.strip().upper()}:"
            f"{abend_code.strip().upper()}"
        )

    def store(
        self,
        job_name: str,
        abend_code: str,
        episode: dict,
    ) -> int:
        """Store an episode and supersede older memory."""

        key = self.subject_key(job_name, abend_code)

        created_at = datetime.now(
            timezone.utc
        ).isoformat()

        payload = json.dumps(episode)

        with closing(self.connect()) as conn:
            with conn:

                conn.execute(
                    """
                    UPDATE episodes
                    SET active = 0
                    WHERE subject_key = ?
                      AND active = 1
                    """,
                    (key,),
                )

                cursor = conn.execute(
                    """
                    INSERT INTO episodes (
                        subject_key,
                        created_at,
                        active,
                        payload
                    )
                    VALUES (?, ?, 1, ?)
                    """,
                    (key, created_at, payload),
                )

                return cursor.lastrowid

    def recall(
        self,
        job_name: str,
        abend_code: str,
    ) -> dict | None:
        """Return only the current active episode."""

        key = self.subject_key(job_name, abend_code)

        with closing(self.connect()) as conn:

            row = conn.execute(
                """
                SELECT episode_id,
                       subject_key,
                       created_at,
                       payload
                FROM episodes
                WHERE subject_key = ?
                  AND active = 1
                """,
                (key,),
            ).fetchone()

        if row is None:
            return None

        return {
            "episode_id": row["episode_id"],
            "subject_key": row["subject_key"],
            "created_at": row["created_at"],
            "episode": json.loads(row["payload"]),
        }