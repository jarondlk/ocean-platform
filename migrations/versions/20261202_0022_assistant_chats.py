"""Saved data-assistant chats, one private list per account.

The serving role gets exactly SELECT/INSERT/UPDATE/DELETE on this one table so
the API can keep each signed-in person's chats; it gains nothing else.
"""
from alembic import op

revision = "20261202_0022"
down_revision = "20261027_0021"
branch_labels = None
depends_on = None

# The serving role of the database being migrated: dev has its own, and never grants to the live one.
SERVING = "CASE current_database() WHEN 'ocean_v1_dev' THEN 'ocean_v1_dev_serving' ELSE 'ocean_v1_serving' END"


def _grant_if_role(statement):
    """Run `statement` (a format() template with %I for the role) when the serving role exists."""
    return ("DO $$ DECLARE r text := " + SERVING + "; BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN "
            "EXECUTE format('" + statement + "', r); END IF; END $$")


def upgrade():
    op.execute(
        "CREATE TABLE assistant_chat (\n"
        "\tuser_id UUID NOT NULL, \n"
        "\tchat_id VARCHAR(48) NOT NULL, \n"
        "\ttitle VARCHAR(80) NOT NULL, \n"
        "\tarchived BOOLEAN NOT NULL, \n"
        "\tmessages_json TEXT NOT NULL, \n"
        "\tcreated_ms BIGINT NOT NULL, \n"
        "\tupdated_ms BIGINT NOT NULL, \n"
        "\tsaved_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n"
        "\tPRIMARY KEY (user_id, chat_id), \n"
        "\tCONSTRAINT ck_assistant_chat_id CHECK (length(chat_id) BETWEEN 2 AND 48), \n"
        "\tCONSTRAINT ck_assistant_chat_size CHECK (length(messages_json) BETWEEN 2 AND 600000), \n"
        "\tCONSTRAINT ck_assistant_chat_times CHECK (created_ms >= 0 AND updated_ms >= 0), \n"
        "\tFOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE\n"
        ")"
    )
    op.execute("CREATE INDEX ix_assistant_chat_user_updated ON assistant_chat (user_id, updated_ms)")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            _grant_if_role("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE assistant_chat TO %I")
        )


def downgrade():
    op.execute("DROP TABLE assistant_chat")
