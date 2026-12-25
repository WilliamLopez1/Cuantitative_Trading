"""Peticiones HTTP con reintentos ante límites y fallos temporales."""

import time

import requests

RETRY_STATUS = {429, 500, 502, 503, 504}


class DataSourceError(RuntimeError):
    """La fuente de datos no pudo responder a la petición."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def get_json(
    session: requests.Session, url: str, params: dict, retries: int = 6, sleep=time.sleep
) -> dict:
    reason = ""
    for attempt in range(retries + 1):
        if attempt:
            sleep(2**attempt)
        try:
            response = session.get(url, params=params, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as error:
            reason = f"error de conexión: {error}"
            continue
        if response.status_code in RETRY_STATUS:
            reason = f"HTTP {response.status_code}"
            continue
        if not response.ok:
            raise DataSourceError(
                f"{url}: HTTP {response.status_code}: {response.text[:300]}", response.status_code
            )
        return response.json()
    raise DataSourceError(f"{url}: sin respuesta tras {retries + 1} intentos ({reason})")
