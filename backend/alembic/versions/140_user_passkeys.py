"""Passkeys (WebAuthn) as an additional way to sign in.

``user_passkeys`` holds only public keys; the private key never leaves the
user's device. ``passkey_challenges`` holds one-time challenges that expire
after a few minutes. Like ``auth_sessions`` both are read before a user is known,
so they carry no row-level security.
"""
from alembic import op

revision = "140_user_passkeys"
down_revision = "139_case_file_briefings"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE user_passkeys (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            credential_id bytea NOT NULL UNIQUE,
            public_key bytea NOT NULL,
            sign_count bigint NOT NULL DEFAULT 0,
            name varchar(80) NOT NULL,
            backed_up boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now(),
            last_used_at timestamptz
        )
    """)
    op.execute("CREATE INDEX ix_user_passkeys_user_id ON user_passkeys (user_id)")
    op.execute("""
        CREATE TABLE passkey_challenges (
            id uuid PRIMARY KEY,
            user_id uuid REFERENCES users(id) ON DELETE CASCADE,
            purpose varchar(16) NOT NULL CHECK (purpose IN ('login', 'register')),
            challenge bytea NOT NULL,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_passkey_challenges_expires_at ON passkey_challenges (expires_at)")
    op.execute("""
        CREATE TRIGGER backup_source_dirty_user_passkeys
        AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON user_passkeys
        FOR EACH STATEMENT EXECUTE FUNCTION mark_backup_source_dirty()
    """)
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON user_passkeys, passkey_challenges TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("passkey_challenges")
    op.drop_table("user_passkeys")
