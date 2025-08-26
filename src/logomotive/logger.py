"""
Logger implementation with structured levels, tags, a @log_call decorator,
and context manager sections.

Levels follow the numeric convention (DEBUG=10 … CRITICAL=50).
Unknown level strings default to INFO (20) for filtering, but their label is shown.
Tags override the level name in the output.
"""

# ========== Imports ==========
from pathlib import Path
from datetime import date, datetime, timedelta
import time
from typing import Union, Callable
from functools import wraps
from dataclasses import dataclass


# ========== Classes ==========
class LoggerError(Exception):
    pass


class Logger:
    """
    A minimal structured logger with levels, tags, decorators, and context managers.

    Args:
        log_file (str | Path): File path for log output.
        timefrm (str): Datetime format string for timestamps.
        verbose (int | str): Console threshold. Messages at or above this level are printed.
        levels (dict): Optional custom level mapping. Defaults to DEBUG=10 … CRITICAL=50.
        min_level (int | str): Minimum level for writing messages to file.
        print_only (bool): If True, only prints to console; no file output.

    Notes:
        - Unknown level strings default to INFO (20) for filtering.
        - Tags override the displayed level label in log lines.
    """

    def __init__(self,
                 log_file: Union[Path, str],
                 timefrm: str = "%Y-%m-%d %H:%M:%S.%f",
                 verbose: Union[int, str] = 10,
                 levels: dict = None,
                 min_level: Union[int, str] = 20,
                 print_only: bool = False,
                 ):

        self.print_only = print_only

        if not isinstance(log_file, Path) and not self.print_only:
            try:
                log_file = Path(log_file)
            except:
                raise LoggerError('log_file must be a Path object or str')

        self.timefrm = timefrm
        self.log_file = log_file

        self.levels = levels if levels else {
            'DEBUG': 10,
            'INFO': 20,
            'WARNING': 30,
            'ERROR': 40,
            'CRITICAL': 50,
        }
        # make reverse level dict
        self.levels_rev = {v: k for k, v in self.levels.items()}

        if isinstance(min_level, str):
            if min_level in self.levels.keys():
                min_level = self.levels[min_level]
            else:
                min_level = 20
        self.min_level = min_level

        self.verbose = self._level_2_num(verbose)

        # initiate and behead logfile
        if not print_only:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write('log: ' + str(self.log_file) + "\n")
                f.write("Date: " + str(date.today()) + "\n")
                f.write("---------------------\n")

    def __repr__(self):
        return f"Logger(log_file={self.log_file}, verbose={self.verbose}, min_level={self.min_level}, print_only={self.print_only})"

    def _level_2_num(self, level):
        if isinstance(level, str):
            if level in self.levels.keys():
                level = self.levels[level]
        return level

    def _level_2_str(self, level):
        if isinstance(level, int):
            if level in self.levels_rev.keys():
                level = self.levels_rev[level]
            else:
                level = str(level)
        return level

    def log(self, message: str, level: Union[int, str] = '', tag: 'str' = None) -> str:
        """
        Write a message to the log.

        Args:
            message: The text to log.
            level: Numeric level (10–50) or string key (e.g. "INFO").
            tag: Optional custom label to show instead of the level name.

        Returns:
            The formatted log line.
        """
        # check if str level can be int
        num_level = self._level_2_num(level)

        # check if verbose triggers print
        if isinstance(num_level, int) and isinstance(self.verbose, int):
            if self.verbose <= num_level:
                print(message)
        elif isinstance(num_level, str) and isinstance(self.verbose, int):
            if self.verbose >= 1:
                print(message)

        if self.print_only:
            return f"print_only is set to {self.print_only}. Not logging to file."

        # check if log shall be skipped for writing to file
        if isinstance(num_level, int):
            if num_level < self.min_level:
                return f"level: {level} below {self.min_level}"

        # determine level str
        str_level = self._level_2_str(level)

        # create timestamp and combine with message for print
        tstamp = datetime.now().strftime(self.timefrm)
        if '.%f' in self.timefrm:
            tstamp = tstamp[:-3]
        log_txt = tstamp + ' [' + (tag if tag else str_level) + '] ' + message + '\n'

        with self.log_file.open("a", encoding="utf-8") as f:
            if message is not None:
                f.write(log_txt)

        return log_txt

    # convinience functions:
    # DEBUG 10 < INFO 20 < WARNING 30 < ERROR 40 < CRITICAL 50
    def debug(self, message: str) -> str:
        return self.log(message, 10)

    def info(self, message: str) -> str:
        return self.log(message, 20)

    def warning(self, message: str) -> str:
        return self.log(message, 30)

    def error(self, message: str) -> str:
        return self.log(message, 40)

    def critical(self, message: str) -> str:
        return self.log(message, 50)

    # decorator for function calling
    def log_call(self, level: Union[str, int] = 'INFO', tag: 'str' = None, timing: bool = False) -> Callable:
        """
        Decorator for logging functions with optional timing

        Returns:
            decorator

        Usage:
            @logger.log_call(level='INFO', timing=True)
            def function():
                ...
        """

        def decorator(f):
            @wraps(f)
            def wrapper(*args, **kwargs):
                fargs = unpack_args_kwargs(args, kwargs)
                _ = self.log(f"Calling function: {f.__name__}({fargs})", level=level, tag=tag)
                if timing:
                    start = time.perf_counter_ns()
                ret = f(*args, **kwargs)
                if timing:
                    elapsed = time.perf_counter_ns() - start
                    _ = self.log(f"{f.__name__}({fargs}). {format_perf_counter_ns(elapsed)}h elapsed", level=level,
                                 tag=tag)
                return ret

            return wrapper

        return decorator

    # returns context manager
    def section(self, label: str = 'section', level: str | int = 20, tag: str = None,
                timing: bool = False) -> "LogSection":
        """
        Context manager for scoped logging.

        Logs BEGIN on entry and END on exit.
        Optionally includes elapsed time and exception info.
        """
        return LogSection(self, label, level, tag, timing)


# lightweight context manager
@dataclass
class LogSection:
    logger: Logger
    label: str = 'section'
    level: str | int = 20
    tag: str = None
    timing: bool = False

    def __repr__(self):
        return f"LogSection(logger = {self.logger}, label = {self.label}, level = {self.level}, tag = {self.tag}, timing = {self.timing})"

    def __enter__(self):
        if self.timing:
            self.start_time = time.perf_counter_ns()
        self.logger.log(f"BEGIN {self.label}", level=self.level, tag=self.tag)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        time_mess = f" {format_perf_counter_ns(time.perf_counter_ns() - self.start_time)} elapsed." if self.timing else ""
        error_mess = f" with ERROR: {exc_type.__name__}: {repr(exc_val)}" if exc_tb else ""
        self.logger.log(f"END {self.label}{error_mess}{time_mess}", level=self.level, tag=self.tag)
        if exc_type:
            return False


# ========== Functions =========
# helpers
def format_seconds(s: float) -> str:
    """Format seconds : int out string: hh:mm:ss.mmm."""
    total_seconds, remainder = divmod(s, 1)
    milliseconds = remainder * 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02.0f}:{minutes:02.0f}:{seconds:02.0f}.{milliseconds:03.0f}"


def format_nano_seconds(ns: int) -> str:
    """Format nano seconds : int out string: hh:mm:ss.mmm."""
    total_seconds, remainder = divmod(ns, (1_000_000_000))
    milliseconds = remainder // 1_000_000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02.0f}:{minutes:02.0f}:{seconds:02.0f}.{milliseconds:03.0f}"


def unpack_args_kwargs(args=None, kwargs=None):
    """Format *args and **kwargs into a string 'a, b, key=val'."""
    args_str = ", ".join(repr(a) for a in args)
    kwargs_str = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    fargs = ", ".join(filter(None, [args_str, kwargs_str]))
    return fargs



