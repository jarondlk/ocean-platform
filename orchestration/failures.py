"""What a log line may say about a failure: the kinds of error and where in OCEAN's code, never their texts."""
from __future__ import annotations

from pathlib import Path
import traceback

ROOT = Path(__file__).resolve().parents[1]


def kinds(failure: BaseException | None) -> str:
    """Such as "CatalogueServiceError < KeyError at orchestration/catalogue_service.py:306": the error and those behind it."""
    found, cause = [], None
    while failure is not None and len(found) < 8:
        own = [f"{path.relative_to(ROOT)}:{line}" for frame, line in traceback.walk_tb(failure.__traceback__)
               if (path := Path(frame.f_code.co_filename)).is_relative_to(ROOT) and "site-packages" not in path.parts]
        if found and not own and failure is not cause:
            break  # not behind it, only handled by a library at the time
        found.append(type(failure).__name__ + (f" at {own[-1]}" if own else ""))
        cause = failure.__cause__
        failure = cause or failure.__context__
    return " < ".join(found)
