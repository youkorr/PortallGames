"""The link that opens a pull request to Gil's repository with its title and text filled in.

python3 -B lien.py BRANCH TITLE BODY.md
"""
from pathlib import Path
import sys
from urllib.parse import urlencode

if len(sys.argv) != 4:
    sys.exit(__doc__)
branch, title, body = sys.argv[1], sys.argv[2], Path(sys.argv[3]).read_text().strip() + '\n'
if '@@' in body:
    sys.exit(sys.argv[3] + ' : il reste une ligne @@…@@ à remplir')
print(f'https://github.com/giltal/ESP32_P4_Launcher/compare/main...youkorr:ESP32_P4_Launcher:{branch}?'
      # These marks may stay as they are in a query, and in a Markdown link: a shorter address
      + urlencode({'quick_pull': 1, 'title': title, 'body': body}, safe=":/,*'!?@"))
