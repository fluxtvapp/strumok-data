"""Запросы к чужим сервисам: несколько попыток, а сервис замолчал — за этот запуск больше не спрашиваем."""
import http.client
import time
import urllib.error
import urllib.request

AGENT = "catalog-data-builder/1.0"


class Silent(Exception):
    """Сервис не ответил."""


class Service:
    """patience — сколько адресов подряд должны остаться без ответа, чтобы считать, что молчит весь сервис; причина тогда в failure."""

    def __init__(self, name, headers=None, timeout=30, tries=4, sleep=time.sleep, patience=1):
        self.name, self.timeout, self.tries, self.sleep, self.patience = name, timeout, tries, sleep, patience
        self.headers = {"User-Agent": AGENT, **(headers or {})}
        self.failure, self.silent = None, 0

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
                    body = response.read()
                self.silent = 0
                return body
            except urllib.error.HTTPError as e:
                e.close()
                if e.code == 404:
                    self.silent = 0
                    return None
                why = f"HTTP {e.code}"
                if e.code in (400, 401, 403):
                    self.silent = self.patience
                    break
            except (OSError, http.client.HTTPException) as e:
                why = type(getattr(e, "reason", e)).__name__
        self.silent += 1
        why = f"{self.name} не отвечает: {why}"
        if self.silent >= self.patience:
            self.failure = why
        raise Silent(why)
