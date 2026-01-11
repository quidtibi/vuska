"""
Configurazione logging per Vuska
"""
import logging
import sys

def setup_logging(log_level: str = "INFO"):
    """
    Configura il logging per l'applicazione Vuska.

    Args:
        log_level: Livello di logging (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    # Converti stringa a livello logging
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Formato log compatibile con uvicorn
    log_format = "%(levelname)s:     %(name)s - %(message)s"

    # Configura root logger solo se non è già configurato
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(log_format))
        root_logger.addHandler(handler)
        root_logger.setLevel(level)

    # Configura logger specifici per vuska
    vuska_logger = logging.getLogger("vuska")
    vuska_logger.setLevel(level)

    # Logger per auto_fetch_service
    auto_fetch_logger = logging.getLogger("vuska.services.auto_fetch_service")
    auto_fetch_logger.setLevel(level)

    # Logger per main
    main_logger = logging.getLogger("vuska.main")
    main_logger.setLevel(level)

    # Logger per uvicorn.error (usato dai routers)
    uvicorn_logger = logging.getLogger("uvicorn.error")
    uvicorn_logger.setLevel(level)
