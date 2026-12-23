"""Exercise real X11 key events while the input method has a full wordbook."""
import os, subprocess, time
from pathlib import Path
result = Path(os.environ['TEST_RESULT'])
start = time.monotonic()
subprocess.run(['xdotool', 'type', '--delay', '4', 'rk ' * 100], check=True, timeout=15)
deadline = start + 20
while time.monotonic() < deadline:
    if result.exists() and result.read_text(encoding='utf-8') == '가 ' * 100:
        print('100 composed words, elapsed seconds:', round(time.monotonic() - start, 2))
        break
    time.sleep(0.05)
else:
    raise SystemExit('lost or delayed keystrokes with a full wordbook')
