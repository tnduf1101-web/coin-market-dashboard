"""Refresh the static website; preserve its last successful data on failure."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

import refresh_stablecoins

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, str(root / 'scripts' / 'fetch_market.py')], check=True)
target = root / 'web' / 'market-data.json'
temporary = target.with_suffix('.tmp')
shutil.copyfile(root / 'market-data.json', temporary)
os.replace(temporary, target)
refresh_stablecoins.refresh(root / 'web' / 'stablecoin-data.json', os.getenv('PAGES_BASE_URL'))
print('Website data refreshed.')
