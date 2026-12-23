"""Name and look of the program. The look itself is in pages/brand.css, one place for the pages, the report and the window."""
import re
from pathlib import Path
NAME = 'Long Form Video Drafter'
def look():
    """the colours and the type, for a page that is opened without the program"""
    return re.search(r':root \{.*?\n\}', (Path(__file__).parents[1] / 'pages' / 'brand.css').read_text(encoding='utf-8'), re.S)[0]
def ground(): return re.search(r'--ground: (#[0-9a-f]{6})', look())[1]
