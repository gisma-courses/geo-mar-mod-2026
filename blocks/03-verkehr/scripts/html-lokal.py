#!/usr/bin/env python3
"""Remove optional online fonts/analytics from a NetLogo Web standalone export.

Export the current .nlogox through NetLogo Web's HTML button first, then run
this script. The embedded simulation, runtime and license notices are retained.
"""
from pathlib import Path
import re
import sys

target = (Path(sys.argv[1]) if len(sys.argv) > 1 else
          Path(__file__).resolve().parents[1] / 'models' / 'verkehr.html')
html = target.read_text()


def optional_script(match):
    script = match.group(0)
    if 'https://www.googletagmanager.com/gtag/js' not in script:
        return script
    # Refuse to drop a runtime bundle if the upstream export layout changes.
    if len(script) > 3000:
        raise ValueError('Analytics is no longer a separate small script; inspect export.')
    return '<!-- Optional NetLogo Web analytics omitted for local course use. -->'


html = re.sub(r'<script\b[^>]*>[\s\S]*?</script\s*>', optional_script, html)
html = re.sub(r'<link\b[^>]*href="https://fonts\.(?:googleapis|gstatic)\.com[^>]*>', '', html)
target.write_text(html)
print(f'Local standalone model: {target} ({target.stat().st_size} bytes)')
