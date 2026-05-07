"""Add system_configs table

Revision ID: 20241223_002
Revises: 20241222_001
Create Date: 2025-12-23
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql
import json
from datetime import datetime
import uuid as uuid_lib

# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade():
    # Create system_configs table
    op.create_table(
        'system_configs',
        sa.Column('config_id', mysql.CHAR(36), nullable=False),
        sa.Column('config_type', sa.String(50), nullable=False),
        sa.Column('config_key', sa.String(100), nullable=False),
        sa.Column('config_value', sa.JSON(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('meta', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('config_id'),
        sa.Index('idx_config_type', 'config_type'),
        sa.Index('idx_config_key', 'config_key'),
        sa.Index('idx_config_type_key', 'config_type', 'config_key', unique=True),
        sa.Index('idx_config_active', 'is_active'),
    )

    # Insert default configurations
    timestamp = int(datetime.utcnow().timestamp())

    default_configs = [
        # Models
        {'type': 'model', 'key': 'gpt-4', 'value': {'display_name': 'GPT-4', 'description': 'OpenAI GPT-4'}},
        {'type': 'model', 'key': 'gpt-3.5-turbo', 'value': {'display_name': 'GPT-3.5 Turbo', 'description': 'OpenAI GPT-3.5'}},
        {'type': 'model', 'key': 'claude-3-opus', 'value': {'display_name': 'Claude 3 Opus', 'description': 'Anthropic Claude'}},
        {'type': 'model', 'key': 'claude-3-sonnet', 'value': {'display_name': 'Claude 3 Sonnet', 'description': 'Anthropic Claude Sonnet'}},

        # Model versions
        {'type': 'model_version', 'key': 'v1.0', 'value': {'display_name': 'Version 1.0', 'description': 'Version 1.0'}},
        {'type': 'model_version', 'key': 'v2.0', 'value': {'display_name': 'Version 2.0', 'description': 'Version 2.0'}},
        {'type': 'model_version', 'key': 'latest', 'value': {'display_name': 'Latest', 'description': 'Latest version'}},

        # Prompt versions
        {'type': 'prompt_version', 'key': 'p1', 'value': {'display_name': 'Prompt v1', 'description': 'Prompt version 1'}},
        {'type': 'prompt_version', 'key': 'p2', 'value': {'display_name': 'Prompt v2', 'description': 'Prompt version 2'}},
        {'type': 'prompt_version', 'key': 'p3', 'value': {'display_name': 'Prompt v3', 'description': 'Prompt version 3'}},
    ]

    # Insert default configurations
    for config in default_configs:
        op.execute(
            sa.text(
                """
                INSERT INTO system_configs (config_id, config_type, config_key, config_value, is_active, meta)
                VALUES (:config_id, :config_type, :config_key, :config_value, 1, :meta)
                """
            ).bindparams(
                config_id=str(uuid_lib.uuid4()),
                config_type=config['type'],
                config_key=config['key'],
                config_value=json.dumps(config['value']),
                meta=json.dumps({"created_at": timestamp})
            )
        )


def downgrade():
    op.drop_table('system_configs')
