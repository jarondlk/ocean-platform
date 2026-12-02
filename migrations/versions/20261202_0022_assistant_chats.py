"""Saved data-assistant chats, one private list per account.

The serving role gets exactly SELECT/INSERT/UPDATE/DELETE on this one table so
the API can keep each signed-in person's chats; it gains nothing else.
"""
from alembic import op

revision = "20261202_0022"
down_revision = "20261027_0021"
branch_labels = None
depends_on = None

SERVING = "ocean_v1_serving"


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
            "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '" + SERVING + "') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE assistant_chat TO " + SERVING + "; END IF; END $$"
        )


def downgrade():
    op.execute("DROP TABLE assistant_chat")
