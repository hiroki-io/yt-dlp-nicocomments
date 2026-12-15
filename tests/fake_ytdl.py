import json
import os
import sys
import time
from pathlib import Path

ASS = """[Script Info]
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,sans-serif,20

[Events]
Format: Layer, Start, End, Style, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Default,comment
"""

arguments = sys.argv[1:]
with open(os.environ["FAKE_YTDL_CALLS"], "a", encoding="utf-8") as calls:
    calls.write(json.dumps(arguments) + "\n")
if "-J" in arguments:
    url = os.environ["FAKE_YTDL_VIDEO"]
    print(json.dumps({"id": "sm9", "title": "video", "url": url, "protocol": "http", "ext": "mkv"}))
    sys.exit()

mode = os.environ.get("FAKE_YTDL_MODE")
if mode == "fail":
    sys.exit("ERROR: the comments failed")
if mode == "slow":
    time.sleep(1)
output = arguments[len(arguments) - arguments[::-1].index("--output")]
prefix = output.partition(":")[2].replace("%(id)s", "sm9").replace("%%", "%")
Path(prefix).parent.mkdir(parents=True, exist_ok=True)
for language in ("en", "ja"):
    Path(f"{prefix}.{language}-comments.ass").write_text(ASS, encoding="utf-8")
if mode == "hang":
    Path(os.environ["FAKE_YTDL_READY"]).touch()
    time.sleep(60)
