"""create account tables"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('accounts',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('username', sa.Text(), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('display_name', sa.Text(), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('is_admin', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('uq_accounts_email_lower', 'accounts', [sa.literal_column('lower(email)')], unique=True)
    op.create_index('uq_accounts_single_admin', 'accounts', ['is_admin'], unique=True, postgresql_where=sa.text('is_admin'))
    op.create_index('uq_accounts_username_lower', 'accounts', [sa.literal_column('lower(username)')], unique=True)
    op.create_table('login_failures',
    sa.Column('username_hash', sa.LargeBinary(), nullable=False),
    sa.Column('failure_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('blocked_until', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('username_hash')
    )
    op.create_table('account_creation_tokens',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('token_hash', sa.LargeBinary(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_by_account_id', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['used_by_account_id'], ['accounts.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash'),
    sa.UniqueConstraint('used_by_account_id')
    )
    op.create_table('logins',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('account_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.LargeBinary(), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_logins_account_id'), 'logins', ['account_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_logins_account_id'), table_name='logins')
    op.drop_table('logins')
    op.drop_table('account_creation_tokens')
    op.drop_table('login_failures')
    op.drop_index('uq_accounts_username_lower', table_name='accounts')
    op.drop_index('uq_accounts_single_admin', table_name='accounts', postgresql_where=sa.text('is_admin'))
    op.drop_index('uq_accounts_email_lower', table_name='accounts')
    op.drop_table('accounts')
