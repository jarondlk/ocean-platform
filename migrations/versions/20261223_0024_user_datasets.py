"""People's own datasets, private to one account.

Two tables: the dataset (name, type, status, answers, check report) and its files,
kept compressed. Both go with the account. The serving role gets exactly
SELECT/INSERT/UPDATE/DELETE on these two tables; it gains nothing else.
"""
from alembic import op

revision = "20261223_0024"
down_revision = "20261203_0023"
branch_labels = None
depends_on = None

# The serving role of the database being migrated: dev has its own, and never grants to the live one.
SERVING = "CASE current_database() WHEN 'ocean_v1_dev' THEN 'ocean_v1_dev_serving' ELSE 'ocean_v1_serving' END"


def _grant_if_role(statement):
    """Run `statement` (a format() template with %I for the role) when the serving role exists."""
    return ("DO $$ DECLARE r text := " + SERVING + "; BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN "
            "EXECUTE format('" + statement + "', r); END IF; END $$")


def upgrade():
    binary = "BYTEA" if op.get_bind().dialect.name == "postgresql" else "BLOB"
    op.execute(
        "CREATE TABLE user_dataset (\n"
        "\tuser_id UUID NOT NULL, \n"
        "\tdataset_id VARCHAR(36) NOT NULL, \n"
        "\tname VARCHAR(120) NOT NULL, \n"
        "\tkind VARCHAR(20) NOT NULL, \n"
        "\tstatus VARCHAR(10) NOT NULL, \n"
        "\tversion INTEGER NOT NULL, \n"
        "\tdetails_json TEXT NOT NULL, \n"
        "\treport_json TEXT NOT NULL, \n"
        "\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n"
        "\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n"
        "\tPRIMARY KEY (user_id, dataset_id), \n"
        "\tCONSTRAINT ck_user_dataset_name CHECK (length(name) BETWEEN 1 AND 120), \n"
        "\tCONSTRAINT ck_user_dataset_status CHECK (status IN ('draft', 'ready', 'off')), \n"
        "\tCONSTRAINT ck_user_dataset_version CHECK (version >= 1), \n"
        "\tCONSTRAINT ck_user_dataset_json CHECK (length(details_json) <= 20000 AND length(report_json) <= 200000), \n"
        "\tFOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE\n"
        ")"
    )
    op.execute(
        "CREATE TABLE user_dataset_file (\n"
        "\tuser_id UUID NOT NULL, \n"
        "\tdataset_id VARCHAR(36) NOT NULL, \n"
        "\tversion INTEGER NOT NULL, \n"
        "\trole VARCHAR(20) NOT NULL, \n"
        "\tfilename VARCHAR(255) NOT NULL, \n"
        "\tsize_bytes BIGINT NOT NULL, \n"
        "\tsha256 VARCHAR(64) NOT NULL, \n"
        "\tcontent_gzip " + binary + " NOT NULL, \n"
        "\tuploaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n"
        "\tPRIMARY KEY (user_id, dataset_id, version, role), \n"
        "\tCONSTRAINT ck_user_dataset_file_size CHECK (size_bytes BETWEEN 1 AND 10485760 AND length(content_gzip) <= 11000000), \n"
        "\tFOREIGN KEY(user_id, dataset_id) REFERENCES user_dataset (user_id, dataset_id) ON DELETE CASCADE\n"
        ")"
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            _grant_if_role("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE user_dataset, user_dataset_file TO %I")
        )


def downgrade():
    op.execute("DROP TABLE user_dataset_file")
    op.execute("DROP TABLE user_dataset")
