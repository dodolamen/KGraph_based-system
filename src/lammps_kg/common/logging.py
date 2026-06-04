# ============================================================
# Logging utility — single logging configuration for all modules
# ============================================================
import logging
import sys

from ..config.settings import get_settings


def setup_logging(name: str = "lammps_kg") -> logging.Logger:
    """Configure and return a logger using global settings."""
    settings = get_settings()
    logger = logging.getLogger(name)

    # Avoid duplicate handlers
    if logger.handlers:
        return logger
   # 设置日志级别：INFO / DEBUG / WARNING
    logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    formatter = logging.Formatter(settings.log_format)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler (optional) 输出到文件
    if settings.log_file:
        file_handler = logging.FileHandler(settings.log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger

# 给每个子模块创建带命名空间的日志器，方便区分日志来源
def get_logger(name: str) -> logging.Logger:
    """Get a logger for a specific module."""
    return logging.getLogger(f"lammps_kg.{name}")
