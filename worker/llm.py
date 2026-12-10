"""Cliente de IA para WORKER — compatible con FreeLLMAPI local.

Endpoint esperado: http://127.0.0.1:3001/v1  (API compatible con OpenAI)

Funciones obligatorias implementadas:
- Autenticación Bearer (clave local; nunca en config.json versionado).
- Detección automática de modelos (GET /models).
- Selección de modelos GRATUITOS (no se usan modelos pagos sin autorización).
- Diagnóstico HTTP 401 con guía concreta de recuperación.
- Reintentos con backoff y recuperación de errores transitorios.
- Límite de consumo por ciclo y por hora (vía Guard).
- Registro de consumo en tabla llm_usage.
- Modo sin conexión: si la IA no responde, el sistema sigue operando
  con plantillas locales (las propuestas generadas se marcan como tales).
"""
import json
import re
import time
import urllib.request
import urllib.error
import socket


class LLMError(Exception):
    pass


class LLMAuthError(LLMError):
    """HTTP 401/403 — diagnóstico accionable."""


class LLMUnavailable(LLMError):
    """Endpoint caído, red local no disponible o modelo inexistente."""


_FREE_HINTS = re.compile(
    r"(free|gratis|gratuito|:free|-free\b|_free\b|qwen|llama|mistral|gemma|phi|deepseek|glm|command-r|openchat|starcoder|codegeex)",
    re.IGNORECASE,
)
_PAID_HINTS = re.compile(
    r"(gpt-4|gpt-5|o1|o3|o4|claude|opus|sonnet|pro\b|ultra|premium|paid)",
    re.IGNORECASE,
)


def _http_json(url, method="GET", headers=None, body=None, timeout=30):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        return e.code, {"error": {"message": detail[:500]}}
    except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as e:
        raise LLMUnavailable(f"No se pudo conectar con {url}: {e}")


class FreeLLMClient:
    def __init__(self, config, db=None, guard=None):
        cfg = (config or {}).get("freellmapi", {}) if isinstance(config, dict) else {}
        self.base_url = (cfg.get("base_url") or "http://127.0.0.1:3001/v1").rstrip("/")
        self.api_key = cfg.get("api_key") or ""
        self.timeout = int(cfg.get("timeout_seconds", 60))
        self.preferred = list(cfg.get("preferred_models") or [])
        self.max_per_cycle = int(cfg.get("max_consumption_per_cycle", 15))
        self._cycle_calls = 0
        self.db = db
        self.guard = guard

    # ---------- estado y diagnóstico ----------
    def _headers(self):
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def diagnose(self):
        """Diagnóstico completo: endpoint, auth, modelos, selección gratuita."""
        report = {"base_url": self.base_url, "reachable": False, "authenticated": False,
                  "models": [], "free_models": [], "selected_model": None, "errors": []}
        try:
            status, data = _http_json(f"{self.base_url}/models",
                                      headers=self._headers(), timeout=self.timeout)
        except LLMUnavailable as e:
            report["errors"].append(str(e))
            report["hint"] = ("FreeLLMAPI no responde. Verificá que esté corriendo en "
                              "http://127.0.0.1:3001 (./scripts/conectar.command).")
            return report
        if status in (401, 403):
            report["errors"].append(f"HTTP {status}: autenticación rechazada")
            report["hint"] = ("HTTP 401: la API key de FreeLLMAPI es inválida o falta. "
                              "Corregí el campo 'freellmapi.api_key' en config.local.json "
                              "o la variable WORKER_LLM_API_KEY, y verificá en "
                              "http://127.0.0.1:3001 → Settings → API Keys.")
            return report
        if status >= 400:
            report["errors"].append(f"HTTP {status}: {data}")
            report["hint"] = "La API respondió con error. Revisá la URL base (debe terminar en /v1)."
            return report
        report["reachable"] = True
        report["authenticated"] = bool(self.api_key)
        models = [m.get("id") for m in (data.get("data") or data.get("models") or [])
                  if isinstance(m, dict) and m.get("id")]
        if not models and isinstance(data, list):
            models = [m.get("id") for m in data if isinstance(m, dict) and m.get("id")]
        report["models"] = models
        report["free_models"] = self.free_models(models)
        try:
            report["selected_model"] = self.select_model(models)
        except LLMError as e:
            report["errors"].append(str(e))
        return report

    @staticmethod
    def free_models(models):
        free = []
        for m in models or []:
            if _PAID_HINTS.search(m):
                continue
            if _FREE_HINTS.search(m):
                free.append(m)
        return free

    def select_model(self, models=None):
        if models is None:
            status, data = _http_json(f"{self.base_url}/models",
                                      headers=self._headers(), timeout=self.timeout)
            if status in (401, 403):
                raise LLMAuthError(self._auth_message(status))
            if status >= 400:
                raise LLMUnavailable(f"HTTP {status} listando modelos: {data}")
            models = [m.get("id") for m in (data.get("data") or []) if m.get("id")]
        for pref in self.preferred:
            if pref in models:
                return pref
        free = self.free_models(models)
        if not free:
            raise LLMUnavailable(
                "No hay modelos gratuitos disponibles. WORKER nunca usa modelos pagos "
                "sin autorización explícita. Agregá uno gratuito en FreeLLMAPI o configurá "
                "'freellmapi.preferred_models' a sabiendas.")
        return free[0]

    @staticmethod
    def _auth_message(status):
        return (f"HTTP {status} desde FreeLLMAPI: autenticación rechazada. "
                "Verificá WORKER_LLM_API_KEY / config.local.json y reiniciá con "
                "./scripts/conectar.command.")

    # ---------- consumo ----------
    def _authorize(self):
        if self.guard is not None:
            self.guard.authorize_llm_call()   # lanza BudgetExceeded/EmergencyStop
        if self._cycle_calls >= self.max_per_cycle:
            raise LLMError(f"Límite de {self.max_per_cycle} llamadas por ciclo alcanzado.")
        self._cycle_calls += 1

    def _record_usage(self, model, usage):
        if self.db is None:
            return
        usage = usage or {}
        self.db.execute(
            "INSERT INTO llm_usage(model, prompt_tokens, completion_tokens, calls) VALUES (?,?,?,1)",
            (model, int(usage.get("prompt_tokens", 0) or 0),
             int(usage.get("completion_tokens", 0) or 0)))

    def begin_cycle(self):
        self._cycle_calls = 0

    # ---------- chat ----------
    def chat(self, messages, max_tokens=900, temperature=0.7, retries=3):
        self._authorize()
        model = self.select_model()
        payload = {"model": model, "messages": messages,
                   "max_tokens": max_tokens, "temperature": temperature}
        last_err = None
        for attempt in range(1, retries + 1):
            try:
                status, data = _http_json(f"{self.base_url}/chat/completions",
                                          method="POST",
                                          headers=self._headers(),
                                          body=payload,
                                          timeout=self.timeout)
            except LLMUnavailable as e:
                last_err = e
                time.sleep(min(2 ** attempt, 8))
                continue
            if status in (401, 403):
                raise LLMAuthError(self._auth_message(status))
            if status == 429:
                # Límite del proveedor gratuito: backoff y reintento.
                last_err = LLMError("HTTP 429 (rate limit del proveedor gratuito)")
                time.sleep(min(2 ** attempt, 16))
                continue
            if status >= 400:
                raise LLMError(f"HTTP {status}: {json.dumps(data)[:300]}")
            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                raise LLMError(f"Respuesta inesperada de la API: {json.dumps(data)[:300]}")
            self._record_usage(model, data.get("usage"))
            return {"content": content, "model": model, "usage": data.get("usage") or {}}
        raise LLMUnavailable(
            f"FreeLLMAPI no respondió tras {retries} intentos. Último error: {last_err}. "
            "El sistema continúa en modo plantillas locales; el panel mostrará la IA como desconectada.")

    def available(self):
        try:
            r = self.diagnose()
            return r.get("reachable", False) and bool(r.get("selected_model"))
        except Exception:
            return False
