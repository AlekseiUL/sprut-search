"""Recognize an explicit privacy boundary before an online provider is selected."""
import re


_EXPLICIT = re.compile(
    r"(?:^|\n)\s*(?:private|confidential|закрыто|конфиденциально|для внутреннего использования)"
    r"\s*[:—–-]|\[(?:private|confidential|закрыто|конфиденциально)\]|"
    r"\b(?:my|our)\s+(?:private|confidential|unpublished)\s+(?:data|results?|measurements?|address|patient|identifier)|"
    r"\b(?:мой|наш\w*|мо[яиёе]\w*)\s+(?:неопубликован\w*|секретн\w*|конфиденциальн\w*)\s+"
    r"(?:данн\w*|результат\w*|измерени\w*|адрес\w*|код\w*)|"
    r"\b(?:internal (?:case|patient|project) id|внутренний (?:код|номер) (?:пациента|проекта))\s*[:#=]|"
    r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", re.I)
_OFFLINE = re.compile(r"\b(?:offline only|(?:do not|don't|never) (?:search|browse|use|access) (?:the )?"
                      r"(?:web|internet|network)|не (?:ищи|ищите) (?:ничего )?в (?:интернете|сети)|"
                      r"without (?:using )?(?:the )?(?:internet|network)|"
                      r"do not (?:use (?:the )?internet|contact external sources)|только офлайн|"
                      r"без (?:выхода в интернет|интернета|сетевых запросов)|не выходи в интернет)\b", re.I)


def private_input(*values):
    return any(isinstance(v, str) and _EXPLICIT.search(v) for v in values)


def requires_offline(value):
    return bool(isinstance(value, str) and _OFFLINE.search(value))


def clarify(text):
    return ("Как сформулировать публичный научный вопрос без закрытых деталей? Можно выбрать офлайн-поиск."
            if re.search("[А-Яа-яЁё]", text) else
            "What public scientific question can I use without private details? Offline lookup is also available.")
