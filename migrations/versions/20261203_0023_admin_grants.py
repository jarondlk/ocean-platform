"""Let the serving role run people administration: invitations, roles and the activity log.

No schema change. The serving role gains SELECT/INSERT/UPDATE on app_user and
user_invitation (invite, first sign-in of an invited address, role/suspend) and
SELECT/INSERT on audit_event (append-only activity log). It gets no DELETE on any
of them, so accounts and history are never removed through the API.
"""
from alembic import op

revision = "20261203_0023"
down_revision = "20261202_0022"
branch_labels = None
depends_on = None

SERVING = "ocean_v1_serving"
GRANTS = {
    "app_user": "SELECT, INSERT, UPDATE",
    "user_invitation": "SELECT, INSERT, UPDATE",
    "audit_event": "SELECT, INSERT",
}


def _each(statement):
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, rights in GRANTS.items():
        op.execute(
            "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '" + SERVING + "') THEN "
            + statement.format(rights=rights, table=table, role=SERVING) + "; END IF; END $$"
        )


def upgrade():
    _each("GRANT {rights} ON TABLE {table} TO {role}")


def downgrade():
    _each("REVOKE INSERT, UPDATE ON TABLE {table} FROM {role}")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '" + SERVING + "') THEN "
            "REVOKE SELECT ON TABLE user_invitation, audit_event FROM " + SERVING + "; END IF; END $$"
        )
