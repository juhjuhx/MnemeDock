"""Resolve this archive's templates in place. Never modify host configuration."""
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parent
for file in ('.mcp.json','orca-plugin.json','index.server.ts'):
    path=root/file
    if path.is_file() and not path.is_symlink():
        raw=path.read_text()
        if '@ROOT@' in raw:
            path.write_text(raw.replace('@ROOT@',json.dumps(str(root))[1:-1]))
print('本機插件已準備。請在宿主啟用此目錄或匯入 .mcp.json。')
