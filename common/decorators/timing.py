import functools
import logging
import time

logger = logging.getLogger("common.decorators.timing")


def log_execution_time(func=None, *, logger_instance=None, log_level=logging.INFO):
    """
    Decorator that calculates and logs the execution duration of a function or method.
    Usage:
        @log_execution_time
        def my_task(): ...

        @log_execution_time(log_level=logging.DEBUG)
        def my_task(): ...
    """
    if func is None:
        return lambda f: log_execution_time(f, logger_instance=logger_instance, log_level=log_level)

    active_logger = logger_instance or logger

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            duration_ms = (time.perf_counter() - start) * 1000.0
            active_logger.log(
                log_level,
                "Executed %s.%s in %.2fms",
                func.__module__,
                func.__qualname__,
                duration_ms,
            )

    return wrapper
