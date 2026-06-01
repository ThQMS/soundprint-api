"""create_initial_tables

Revision ID: a1b2c3d4e5f0
Revises:
Create Date: 2026-05-29 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f0"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ---------------------------------------------------------------------------
# Shared enum — created once, referenced by identification_requests.
# ---------------------------------------------------------------------------
_identification_status = sa.Enum(
    "identified",
    "not_found",
    "error",
    name="identification_status",
)


def upgrade() -> None:
    # -----------------------------------------------------------------------
    # tracks
    # -----------------------------------------------------------------------
    op.create_table(
        "tracks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("musicbrainz_id", sa.String(64), nullable=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("artist", sa.String(512), nullable=False),
        sa.Column("album", sa.String(512), nullable=True),
        sa.Column("release_year", sa.Integer(), nullable=True),
        sa.Column("isrc", sa.String(32), nullable=True),
        sa.Column("acoustid_fingerprint_id", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("musicbrainz_id", name="uq_tracks_musicbrainz_id"),
    )
    # musicbrainz_id already covered by the UNIQUE index; add an extra one
    # only for non-unique artist lookups.
    op.create_index("ix_tracks_musicbrainz_id", "tracks", ["musicbrainz_id"])
    op.create_index("ix_tracks_artist", "tracks", ["artist"])

    # -----------------------------------------------------------------------
    # identification_requests
    # -----------------------------------------------------------------------
    op.create_table(
        "identification_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("track_id", sa.UUID(), nullable=True),
        sa.Column("fingerprint_hash", sa.String(64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", _identification_status, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("processing_ms", sa.Integer(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("audio_duration_seconds", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["tracks.id"],
            name="fk_identification_requests_track_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_identification_requests_track_id",
        "identification_requests",
        ["track_id"],
    )
    op.create_index(
        "ix_identification_requests_created_at",
        "identification_requests",
        ["created_at"],
    )
    op.create_index(
        "ix_identification_requests_status",
        "identification_requests",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index("ix_identification_requests_status", "identification_requests")
    op.drop_index("ix_identification_requests_created_at", "identification_requests")
    op.drop_index("ix_identification_requests_track_id", "identification_requests")
    op.drop_table("identification_requests")

    op.drop_index("ix_tracks_artist", "tracks")
    op.drop_index("ix_tracks_musicbrainz_id", "tracks")
    op.drop_table("tracks")

    # Drop the PostgreSQL ENUM type after both tables are gone.
    _identification_status.drop(op.get_bind(), checkfirst=True)
