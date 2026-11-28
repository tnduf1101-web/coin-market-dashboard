"""Refresh the static website; preserve its last successful data on failure."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, str(root / 'scripts' / 'fetch_market.py')], check=True)
target = root / 'web' / 'market-data.json'
temporary = target.with_suffix('.tmp')
shutil.copyfile(root / 'market-data.json', temporary)
os.replace(temporary, target)
print('Website data refreshed.')
