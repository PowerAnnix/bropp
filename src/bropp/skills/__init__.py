"""Skills: reusable instruction templates carried by markdown.

Loading is isomorphic to opencode / pi's skills: read the .md and inject the system prompt.
When a script needs to run, bropp executes it itself rather than handing it to the model.
"""

from __future__ import annotations

from importlib.resources import files


def load(name: str) -> str:
    """Load a skill by name (without the .md suffix)."""
    return files("bropp.skills").joinpath(f"{name}.md").read_text(encoding="utf-8")
