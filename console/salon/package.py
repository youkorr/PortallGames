"""Legacy path. The historical Portall-Suite.sh is frozen at catalogue 2."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).resolve().parents[1]/'community/package.py'),run_name='__main__')
