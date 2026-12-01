"""List every folder, tag and feed in your Inoreader account. Tags marked "tag"
are the email sections (picked up automatically). Uses 2 API requests.

Run:  python scripts/list_streams.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.config import load_secrets  # noqa: E402
from ingestion.inoreader_client import InoreaderClient  # noqa: E402

load_secrets()
client = InoreaderClient()
client.authenticate()
# "user/-/" means "the logged-in user": same result, and keeps your account id out of git.
streams = [(re.sub(r"^user/\d+/", "user/-/", sid), kind) for sid, kind in client.list_streams()]

print("\nFolders and tags (every 'tag' is an email section):")
for sid, kind in streams:
    if "/label/" in sid:
        print(f"  {sid:<55} {kind}")

print("\nIndividual feeds:")
for sid, kind in streams:
    if sid.startswith("feed/"):
        print(f"  {sid:<55} {kind}")
