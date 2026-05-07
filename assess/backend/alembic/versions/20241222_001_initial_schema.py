"""Initial schema

Revision ID: 001
Revises:
Create Date: 2024-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create tasks table
    op.create_table(
        'tasks',
        sa.Column('task_id', mysql.CHAR(36), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('desc', sa.Text(), nullable=True),
        sa.Column('ctx_ids', sa.JSON(), nullable=False),
        sa.Column('judger_ids', sa.JSON(), nullable=False),
        sa.Column('default_judger_id', mysql.CHAR(36), nullable=True),
        sa.Column('judge_output_spec', sa.JSON(), nullable=False),
        sa.Column('meta', sa.JSON(), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('task_id'),
        sa.Index('idx_task_name', 'name'),
        sa.Index('idx_default_judger', 'default_judger_id'),
    )

    # Create contexts table
    op.create_table(
        'contexts',
        sa.Column('ctx_id', mysql.CHAR(36), nullable=False),
        sa.Column('msc_prompt', sa.Text(), nullable=False),
        sa.Column('input', sa.JSON(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.Column('meta', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('ctx_id'),
        sa.Index('idx_ctx_tags', 'tags', mysql_length=255),
    )

    # Create responses table
    op.create_table(
        'responses',
        sa.Column('resp_id', mysql.CHAR(36), nullable=False),
        sa.Column('ctx_id', mysql.CHAR(36), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('producer', sa.JSON(), nullable=False),
        sa.Column('meta', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('resp_id'),
        sa.Index('idx_resp_ctx', 'ctx_id'),
    )

    # Create judgers table
    op.create_table(
        'judgers',
        sa.Column('judger_id', mysql.CHAR(36), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('llm_backend', sa.JSON(), nullable=False),
        sa.Column('prompt_template', sa.Text(), nullable=False),
        sa.Column('meta', sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint('judger_id'),
        sa.UniqueConstraint('name'),
        sa.Index('idx_judger_name', 'name'),
    )

    # Create evaluations table
    op.create_table(
        'evaluations',
        sa.Column('eval_id', mysql.CHAR(36), nullable=False),
        sa.Column('ctx_id', mysql.CHAR(36), nullable=False),
        sa.Column('resp_id', mysql.CHAR(36), nullable=False),
        sa.Column('judger_id', mysql.CHAR(36), nullable=True),
        sa.Column('raw_judge', sa.JSON(), nullable=True),
        sa.Column('grade_parse', sa.JSON(), nullable=True),
        sa.Column('grade', sa.Integer(), nullable=True),
        sa.Column('human_review', sa.JSON(), nullable=True),
        sa.Column('meta', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('eval_id'),
        sa.Index('idx_eval_ctx', 'ctx_id'),
        sa.Index('idx_eval_resp', 'resp_id'),
        sa.Index('idx_eval_judger', 'judger_id'),
        sa.Index('idx_eval_ctx_resp', 'ctx_id', 'resp_id'),
        sa.Index('idx_eval_grade', 'grade'),
    )


def downgrade() -> None:
    op.drop_table('evaluations')
    op.drop_table('judgers')
    op.drop_table('responses')
    op.drop_table('contexts')
    op.drop_table('tasks')
