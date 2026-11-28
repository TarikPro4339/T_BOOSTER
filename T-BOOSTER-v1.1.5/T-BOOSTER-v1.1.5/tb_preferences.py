"""Per-user interface preferences shared across application versions."""

import json
import os
from pathlib import Path


class Preferences:
    def __init__(self, page_names):
        local_data = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        self.path = local_data / "TBooster" / "interface.json"
        self.theme = "dark"
        self.reduced_motion = False
        self.favorites = []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return
        if not isinstance(data, dict):
            return
        if data.get("theme") in ("dark", "light"):
            self.theme = data["theme"]
        self.reduced_motion = data.get("reduced_motion") is True
        if isinstance(data.get("favorites"), list):
            self.favorites = list(dict.fromkeys(
                page for page in data["favorites"] if isinstance(page, str) and page in page_names
            ))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        data = {"theme": self.theme, "reduced_motion": self.reduced_motion, "favorites": self.favorites}
        try:
            draft.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            draft.replace(self.path)
        finally:
            draft.unlink(missing_ok=True)
