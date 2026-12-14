# Copyright (c) 2026 spellbot@lexicalunit.com

"""
Moves cEDH out of the bracket system.

Bracket 5 used to mean cEDH. Now it means Unlimited, and cEDH is a format with no bracket.
Channels defaulting to bracket 5 become cEDH channels, as do games still waiting for players
at bracket 5, so they keep matching the games those channels create. Games in the cEDH format
lose the bracket 5 that was forced onto them. Alerts that asked for bracket 5 ask for cEDH.

Revision ID: 3b7e9c41d2a8
Revises: 5d1e0c7a9b42
Create Date: 2026-12-14 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "3b7e9c41d2a8"
down_revision = "5d1e0c7a9b42"
branch_labels = None
depends_on = None

# Enum values are written out as of this revision, so later enum changes can't alter this:
# 1 is `GameBracket.NONE`, 6 is `GameBracket.BRACKET_5`, 21 is `GameFormat.CEDH`, and there are
# 24 formats.
#
# An alert's formats and brackets must both match, and a cEDH game passes the bracket filter
# whenever the alert lists cEDH. So an alert that only wanted bracket 5 becomes a cEDH alert.
# One that also wanted other brackets keeps them and adds cEDH to its formats; when it had no
# formats (meaning any), it gets every format so cEDH joins without dropping the rest.
STATEMENTS = (
    """
    UPDATE channels
    SET default_format = 21, default_bracket = 1
    WHERE default_bracket = 6 OR default_format = 21
    """,
    """
    UPDATE games
    SET format = 21, bracket = 1
    WHERE bracket = 6 AND started_at IS NULL AND deleted_at IS NULL
    """,
    "UPDATE games SET bracket = 1 WHERE format = 21 AND bracket != 1",
    """
    UPDATE alerts
    SET preferences = alerts.preferences || jsonb_build_object(
        'brackets', m.brackets,
        'formats', CASE
            WHEN m.brackets = '[]'::jsonb THEN '[21]'::jsonb
            WHEN m.any_format THEN to_jsonb(ARRAY(SELECT generate_series(1, 24)))
            ELSE m.formats_with_cedh
        END
    )
    FROM (
        SELECT
            id,
            (
                SELECT coalesce(jsonb_agg(b ORDER BY b), '[]'::jsonb)
                FROM jsonb_array_elements(preferences->'brackets') b
                WHERE b <> '6'::jsonb
            ) AS brackets,
            (
                SELECT jsonb_agg(f ORDER BY f)
                FROM (
                    SELECT jsonb_array_elements(coalesce(preferences->'formats', '[]'::jsonb)) f
                    UNION
                    SELECT '21'::jsonb
                ) formats
            ) AS formats_with_cedh,
            coalesce(jsonb_array_length(preferences->'formats'), 0) = 0 AS any_format
        FROM alerts
        WHERE preferences->'brackets' @> '[6]'::jsonb
    ) m
    WHERE alerts.id = m.id
    """,
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(sa.text(statement))


def downgrade() -> None:
    # Bracket 5 and cEDH were merged before this, so there's no telling them apart to undo it.
    pass
