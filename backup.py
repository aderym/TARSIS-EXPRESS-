import sqlite3, os, datetime
from pathlib import Path
p=Path(os.getenv('DATA_DIR','data')); out=Path(os.getenv('BACKUP_DIR','backups')); out.mkdir(exist_ok=True,parents=True)
with sqlite3.connect(p/'tarsis.sqlite') as src, sqlite3.connect(out/('tarsis-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.sqlite')) as dst: src.backup(dst)
