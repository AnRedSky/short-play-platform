"""Revision 0027: 音频域音色档案、音频资产与字幕轨表。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0027_audio_closure"
down_revision = "0026_creative_closure"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    ]


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS voice_profile_code_seq START WITH 1")
    op.execute("CREATE SEQUENCE IF NOT EXISTS audio_asset_code_seq START WITH 1")

    op.create_table(
        "voice_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("character_name", sa.String(length=120), nullable=False),
        sa.Column("language", sa.String(length=40), nullable=False, server_default="普通话"),
        sa.Column("timbre", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("rate", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("emotion_range", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("coverage", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("rights_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("rights_expires_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="启用"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint("code", name="uq_voice_profiles_code"),
        sa.UniqueConstraint(
            "project_id", "character_name", "language", name="uq_voice_profiles_character"
        ),
    )
    op.create_index("ix_voice_profiles_project_id", "voice_profiles", ["project_id"])
    op.create_index("ix_voice_profiles_rights_expires_on", "voice_profiles", ["rights_expires_on"])

    op.create_table(
        "audio_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="配乐"),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("rights_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("rights_expires_on", sa.Date(), nullable=True),
        sa.Column("used_in", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("mix_note", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待审核"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint("code", name="uq_audio_assets_code"),
    )
    op.create_index("ix_audio_assets_project_id", "audio_assets", ["project_id"])
    op.create_index("ix_audio_assets_rights_expires_on", "audio_assets", ["rights_expires_on"])

    op.create_table(
        "subtitle_tracks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=20), nullable=False, server_default="v1"),
        sa.Column("line_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("timeline_note", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("review_status", sa.String(length=30), nullable=False, server_default="处理中"),
        sa.Column("style_note", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待校对"),
        *_timestamps(),
        sa.UniqueConstraint(
            "project_id", "episode_number", "version", name="uq_subtitle_tracks_version"
        ),
    )
    op.create_index("ix_subtitle_tracks_project_id", "subtitle_tracks", ["project_id"])
    op.create_index(
        "ix_subtitle_tracks_episode_number", "subtitle_tracks", ["episode_number"]
    )


def downgrade() -> None:
    op.drop_index("ix_subtitle_tracks_episode_number", table_name="subtitle_tracks")
    op.drop_index("ix_subtitle_tracks_project_id", table_name="subtitle_tracks")
    op.drop_table("subtitle_tracks")
    op.drop_index("ix_audio_assets_rights_expires_on", table_name="audio_assets")
    op.drop_index("ix_audio_assets_project_id", table_name="audio_assets")
    op.drop_table("audio_assets")
    op.drop_index("ix_voice_profiles_rights_expires_on", table_name="voice_profiles")
    op.drop_index("ix_voice_profiles_project_id", table_name="voice_profiles")
    op.drop_table("voice_profiles")
    op.execute("DROP SEQUENCE IF EXISTS audio_asset_code_seq")
    op.execute("DROP SEQUENCE IF EXISTS voice_profile_code_seq")
