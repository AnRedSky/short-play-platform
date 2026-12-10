"""Logging setup shared by the API, the Celery worker and Celery beat."""

import logging
import sys

# 本模块自己挂的 handler 用这个名字标记：重复配置时只替换自己的那一个，
# 不动别人（例如测试框架的捕获器）已经挂在根 logger 上的 handler。
CONSOLE_HANDLER_NAME = "short-play-platform-console"


def configure_logging(level: str = "INFO", *, process: str = "api") -> None:
    """Configure root logging once per process.

    ``process`` only labels the output so a mixed worker/beat log is readable.

    这里刻意不用 ``dictConfig``：它会清空根 logger 上已有的 handler，
    把进程里其他人挂的捕获器（测试框架的日志捕获就是这种）一起冲掉。
    改为只替换本模块自己的 handler，其余原样保留。
    """
    root = logging.getLogger()
    root.setLevel(level.upper())
    for handler in list(root.handlers):
        if getattr(handler, "name", "") == CONSOLE_HANDLER_NAME:
            root.removeHandler(handler)
            handler.close()
    console = logging.StreamHandler(sys.stdout)
    console.name = CONSOLE_HANDLER_NAME
    console.setFormatter(
        logging.Formatter(f"%(asctime)s %(levelname)s [{process}] %(name)s %(message)s")
    )
    root.addHandler(console)
    # 进程内其他环节（例如 ASGI 服务器自带的日志配置）可能把已经存在的 logger
    # 标记为 disabled，那些 logger 会彻底不出声。本项目的 logger 一律恢复。
    for name, logger in root.manager.loggerDict.items():
        if name.startswith("app.") and isinstance(logger, logging.Logger):
            logger.disabled = False


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
