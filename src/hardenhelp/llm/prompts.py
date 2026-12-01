"""Load versioned prompts from the project's prompts directory."""

import re
from pathlib import Path


def load_prompt(directory: Path, name: str) -> str:
    """Load a prompt file and fail clearly if it is missing or empty."""
    path = directory / f"{name}.md"
    prompt = path.read_text(encoding="utf-8").strip()

    if not prompt:
        raise ValueError(f"Prompt file is empty: {path}")

    return prompt


def latest(directory: Path, name: str) -> str:
    """Return the latest version of a prompt, such as extract_v1."""
    pattern = re.compile(rf"^{re.escape(name)}_v(\d+)$")
    versions = []

    for path in directory.glob(f"{name}_v*.md"):
        match = pattern.fullmatch(path.stem)
        if match:
            versions.append((int(match.group(1)), path.stem))

    if not versions:
        raise FileNotFoundError(f"No versioned prompt found for '{name}' in {directory}")

    return max(versions)[1]


def read_prompt(directory: Path, version: str) -> str:
    """Read a specific versioned prompt."""
    return load_prompt(directory, version)
