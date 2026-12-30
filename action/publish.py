#!/usr/bin/env python3
"""Publish compiled Engrami editions to a hub: the Action's `publish` command.

The implementation is the library's `engrami.publish` (also behind `engrami publish`), imported
from this checkout of the repository: nothing is installed, and only the standard library runs.

Credentials: with `permissions: id-token: write`, GitHub's OIDC token (ACTIONS_ID_TOKEN_REQUEST_URL
and ACTIONS_ID_TOKEN_REQUEST_TOKEN, set by the runner) is exchanged at the hub for a short-lived
publish token, for a repository linked on Engrami; ENGRAMI_TOKEN is the fallback.

Configuration comes from the environment (set by action.yml):
  ENGRAMI_HUB_URL  hub base URL (https, or http on localhost)
  ENGRAMI_TOKEN    per-deck bearer token, optional with OIDC (never printed)
  ENGRAMI_DECK     the `deck` input, <handle>/<deck-id> (default: the editions' deck.id)
  ENGRAMI_PATH     compiled dist folder (default: dist)
  ENGRAMI_MAX_BYTES  largest archive sent, in bytes (default: 104857600, the
                    hub's default upload limit); a larger one fails before sending
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cli" / "src"))

from engrami.publish import (  # noqa: E402
    DEFAULT_MAX_BYTES,
    POST_TIMEOUT,
    main_from_env,
)

__all__ = ["DEFAULT_MAX_BYTES", "POST_TIMEOUT", "main_from_env"]

if __name__ == "__main__":
    sys.exit(main_from_env(os.environ))
