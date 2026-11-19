"""
Uvicorn logging configuration for RiskUW.
This is used by uvicorn to set up logging with our custom handlers.
"""
import os
import logging
import logging.handlers
import sys

LOG_DIR = "/app/logs"

def get_logging_config(log_level: str = "INFO", log_format: str = "json") -> dict:
    """Get uvicorn logging configuration dict."""

    handlers = ["console"]
    handler_configs = {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json" if log_format == "json" else "default",
            "stream": "ext://sys.stdout",
        }
    }

    # Add file handler if log directory exists and is writable
    if os.path.isdir(LOG_DIR) and os.access(LOG_DIR, os.W_OK):
        handlers.append("file")
        handler_configs["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "formatter": "json" if log_format == "json" else "default",
            "filename": os.path.join(LOG_DIR, "app.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10MB
            "backupCount": 5,
        }

    formatters = {
        "json": {
            "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
            "timestamp": True,
        },
        "default": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    }

    # If python-json-logger not available, fall back to default
    try:
        import pythonjsonlogger  # noqa: F401
    except ImportError:
        formatters = {
            "json": {
                "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
            },
            "default": {
                "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
            },
        }

    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": formatters,
        "handlers": handler_configs,
        "root": {
            "level": log_level.upper(),
            "handlers": handlers,
        },
        "loggers": {
            "uvicorn": {
                "level": "INFO",
                "handlers": handlers,
                "propagate": False,
            },
            "uvicorn.error": {
                "level": "INFO",
                "handlers": handlers,
                "propagate": False,
            },
            "uvicorn.access": {
                "level": "WARNING",
                "handlers": handlers,
                "propagate": False,
            },
        },
    }


def configure_logging(log_level: str = "INFO", log_format: str = "json") -> None:
    """Configure logging directly (for use outside uvicorn)."""
    config = get_logging_config(log_level, log_format)
    logging.config.dictConfig(config)


if __name__ == "__main__":
    import logging.config
    configure_logging()