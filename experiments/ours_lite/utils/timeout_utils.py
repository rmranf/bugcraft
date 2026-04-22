from __future__ import annotations

import concurrent.futures
from typing import Any, Callable


def run_with_timeout(func: Callable[..., Any], timeout_sec: int, *args: Any, **kwargs: Any) -> Any:
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(func, *args, **kwargs)
        return future.result(timeout=timeout_sec)
