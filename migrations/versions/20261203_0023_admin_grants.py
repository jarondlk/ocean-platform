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

# The serving role of the database being migrated: dev has its own, and never grants to the live one.
SERVING = "CASE current_database() WHEN 'ocean_v1_dev' THEN 'ocean_v1_dev_serving' ELSE 'ocean_v1_serving' END"


def _grant_if_role(statement):
    """Run `statement` (a format() template with %I for the role) when the serving role exists."""
    return ("DO $$ DECLARE r text := " + SERVING + "; BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN "
            "EXECUTE format('" + statement + "', r); END IF; END $$")
GRANTS = {
    "app_user": "SELECT, INSERT, UPDATE",
    "user_invitation": "SELECT, INSERT, UPDATE",
    "audit_event": "SELECT, INSERT",
}


def _each(statement):
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, rights in GRANTS.items():
        op.execute(_grant_if_role(statement.format(rights=rights, table=table, role="%I")))


def upgrade():
    _each("GRANT {rights} ON TABLE {table} TO {role}")


def downgrade():
    _each("REVOKE INSERT, UPDATE ON TABLE {table} FROM {role}")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_grant_if_role("REVOKE SELECT ON TABLE user_invitation, audit_event FROM %I"))
