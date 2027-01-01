"""Запросы к чужим сервисам: несколько попыток, а сдался — за этот запуск больше не спрашиваем."""
import http.client
import time
import urllib.error
import urllib.request

AGENT = "catalog-data-builder/1.0"


class Silent(Exception):
    """Сервис не ответил."""


class Service:
    def __init__(self, name, headers=None, timeout=30, tries=4, sleep=time.sleep):
        self.name, self.timeout, self.tries, self.sleep = name, timeout, tries, sleep
        self.headers = {"User-Agent": AGENT, **(headers or {})}
        self.failure = None

    def get(self, url):
        """Ответ; None — такого нет (404). Адрес в сообщения не попадает: журнал открыт всем."""
        request = urllib.request.Request(url, headers=self.headers)
        for attempt in range(self.tries):
            if self.failure:
                raise Silent(self.failure)
            if attempt:
                self.sleep(2 ** (attempt - 1))
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return response.read()
            except urllib.error.HTTPError as e:
                e.close()
                if e.code == 404:
                    return None
                why = f"HTTP {e.code}"
                if e.code in (400, 401, 403):
                    break
            except (OSError, http.client.HTTPException) as e:
                why = type(getattr(e, "reason", e)).__name__
        self.failure = f"{self.name} не отвечает: {why}"
        raise Silent(self.failure)
