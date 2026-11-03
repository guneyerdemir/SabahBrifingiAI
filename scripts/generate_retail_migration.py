"""
Alembic migration generation script for SabahBrifingiAI Retail Edition.
Compares Base.metadata against an empty memory database to generate
the full DDL migration script.
"""

import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alembic.migration import MigrationContext
from alembic.autogenerate import produce_migrations, render_python_code
from sqlalchemy import create_engine
from backend.app.models import Base

eng = create_engine('sqlite:///:memory:')
mc = MigrationContext.configure(eng.connect())
m = produce_migrations(mc, Base.metadata)

upgrade_code = render_python_code(m.upgrade_ops)
downgrade_code = render_python_code(m.downgrade_ops)

header = '''"""create retail edition tables

Revision ID: 1a0f14e11745
Revises: 
Create Date: 2026-11-04 00:45:38.200386

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from backend.app.core.types import PreciseDecimal

revision: str = '1a0f14e11745'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
'''

footer = '''
def downgrade() -> None:
'''

indented_upgrade = "\n".join("    " + line if line.strip() else "" for line in upgrade_code.splitlines())
indented_downgrade = "\n".join("    " + line if line.strip() else "" for line in downgrade_code.splitlines())

full_content = header + indented_upgrade + "\n" + footer + indented_downgrade + "\n"

with open("alembic/versions/1a0f14e11745_create_retail_edition_tables.py", "w", encoding="utf-8") as f:
    f.write(full_content)

print("Migration successfully populated into alembic/versions/1a0f14e11745_create_retail_edition_tables.py")
