"""add agent description and use cases

Revision ID: d9d5f2c3b7a1
Revises: 76c269a4efbe
Create Date: 2026-12-02 07:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd9d5f2c3b7a1'
down_revision = '76c269a4efbe'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    def column_exists(table_name: str, column_name: str) -> bool:
        try:
            return any(
                column['name'] == column_name
                for column in inspector.get_columns(table_name)
            )
        except sa.exc.NoSuchTableError:
            return False

    if not column_exists('agents', 'description'):
        op.add_column(
            'agents',
            sa.Column('description', sa.String(length=1000), nullable=True),
        )

    if not column_exists('agent_profiles', 'use_cases'):
        op.add_column(
            'agent_profiles',
            sa.Column(
                'use_cases',
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
        )

    if column_exists('agent_profiles', 'use_cases'):
        op.execute("UPDATE agent_profiles SET use_cases = '[]' WHERE use_cases IS NULL")
        with op.batch_alter_table('agent_profiles', schema=None) as batch_op:
            batch_op.alter_column(
                'use_cases',
                existing_type=sa.JSON(),
                server_default=None,
            )


def downgrade() -> None:
    op.drop_column('agent_profiles', 'use_cases')
    op.drop_column('agents', 'description')
