"""HTTP común: SSL robusto (certifi si está disponible) y JSON con errores honestos.

En python.org para macOS suele faltar el certificado raíz; certifi (ya instalado
en la Mac del usuario) o el contexto por defecto cubren ambos casos.
"""
import json
import ssl
import urllib.error
import urllib.request


class HttpError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def ssl_context():
    try:
        import certifi  # opcional; presente en la Mac del usuario
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def http_request(url, method="GET", headers=None, body=None, timeout=25, data_form=None):
    """Devuelve (status, dict_json_o_texto). Lanza HttpError en fallos de red."""
    data = None
    ctype = None
    if data_form is not None:
        import urllib.parse
        data = urllib.parse.urlencode(data_form).encode("utf-8")
        ctype = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        ctype = "application/json"
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if ctype:
        req.add_header("Content-Type", ctype)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw or "{}")
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw or "{}")
        except Exception:
            payload = {"error": raw[:500]}
        return e.code, payload
    except Exception as e:
        raise HttpError(f"{url}: {e}")


def http_json(url, method="GET", headers=None, body=None, timeout=25, data_form=None):
    status, payload = http_request(url, method=method, headers=headers, body=body,
                                   timeout=timeout, data_form=data_form)
    if isinstance(payload, str):
        payload = {"error": payload[:500]}
    return status, payload
