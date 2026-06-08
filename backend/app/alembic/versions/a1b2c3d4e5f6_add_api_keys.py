"""Add api_key and api_key_audit_log tables

Revision ID: a1b2c3d4e5f6
Revises: fe56fa70289e
Create Date: 2026-06-08 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    # ### api_key ###
    op.create_table(
        'api_key',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column('scopes', sa.JSON(), nullable=False),
        sa.Column('rate_limit_per_min', sa.Integer(), nullable=False),
        sa.Column('key_prefix', sqlmodel.sql.sqltypes.AutoString(length=12), nullable=False),
        sa.Column('key_hash', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['owner_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_api_key_key_prefix'), 'api_key', ['key_prefix'], unique=False)
    op.create_index(op.f('ix_api_key_key_hash'), 'api_key', ['key_hash'], unique=True)
    op.create_index(op.f('ix_api_key_owner_id'), 'api_key', ['owner_id'], unique=False)

    # ### api_key_audit_log ###
    op.create_table(
        'api_key_audit_log',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('api_key_id', sa.Uuid(), nullable=False),
        sa.Column('revoked_by_user_id', sa.Uuid(), nullable=False),
        sa.Column('action', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['api_key_id'], ['api_key.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['revoked_by_user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_api_key_audit_log_api_key_id'),
        'api_key_audit_log',
        ['api_key_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_api_key_audit_log_revoked_by_user_id'),
        'api_key_audit_log',
        ['revoked_by_user_id'],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f('ix_api_key_audit_log_revoked_by_user_id'), table_name='api_key_audit_log')
    op.drop_index(op.f('ix_api_key_audit_log_api_key_id'), table_name='api_key_audit_log')
    op.drop_table('api_key_audit_log')
    op.drop_index(op.f('ix_api_key_owner_id'), table_name='api_key')
    op.drop_index(op.f('ix_api_key_key_hash'), table_name='api_key')
    op.drop_index(op.f('ix_api_key_key_prefix'), table_name='api_key')
    op.drop_table('api_key')
