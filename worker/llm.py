"""Capa LLM de WORKER con proveedores: FreeLLMAPI (primario) y FCC (alternativo).

Compatible OpenAI (`POST {base}/chat/completions`, `GET {base}/models`).
- Detecta automáticamente el endpoint (prueba base_url y variantes con/sin /v1).
- Autentica con Bearer; diagnóstico HTTP 401/403 con guía de recuperación.
- Selecciona SIEMPRE modelos gratuitos; jamás usa pagos sin autorización explícita.
- Recuperación ante desconexiones de Internet o de la IA:
  circuit breaker (pausa 5 min tras N fallos), reintentos con backoff,
  y fallback operativo a plantillas locales (el ciclo sigue corriendo).
- Bajo consumo: max_tokens acotado, límites por hora y por ciclo,
  y concurrencia controlada por el motor (max_concurrent_agents, por defecto 2).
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
    """HTTP 401/403 — credenciales inválidas."""


class LLMUnavailable(LLMError):
    """Endpoint caído o sin red."""


_FREE_HINTS = re.compile(
    r"(free|gratis|gratuito|:free|-free\b|_free\b|qwen|llama|mistral|gemma|phi|deepseek|glm|openchat|starcoder|codegeex|cerebras|groq|hf\b|huggingface)",
    re.IGNORECASE,
)
_PAID_HINTS = re.compile(
    r"(gpt-4|gpt-5|o1|o3|o4|claude|opus|sonnet|pro\b|ultra|premium|paid|gpt-4o-mini-paid)",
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


def _candidate_urls(base_url):
    base = (base_url or "").rstrip("/")
    out = []
    if base:
        out.append(base)
        if not base.endswith("/v1"):
            out.append(base + "/v1")
        else:
            out.append(base[:-3])  # sin /v1
    # Local por defecto
    for cand in ("http://127.0.0.1:3001/v1", "http://127.0.0.1:3001"):
        if cand not in out:
            out.append(cand)
    return out


class ProviderClient:
    """Cliente para un proveedor compatible OpenAI (FreeLLMAPI o FCC)."""

    def __init__(self, name, base_url, api_key, preferred=None, timeout=60):
        self.name = name
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.timeout = int(timeout)
        self.preferred = list(preferred or [])
        self._breaker_failures = 0
        self._breaker_until = 0.0

    # ---------- circuito de seguridad ----------
    def breaker_open(self):
        return time.time() < self._breaker_until

    def _breaker_trip(self):
        self._breaker_failures += 1
        if self._breaker_failures >= 3:
            self._breaker_until = time.time() + 300  # 5 minutos de pausa

    def _breaker_ok(self):
        self._breaker_failures = 0
        self._breaker_until = 0.0

    def _headers(self):
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    # ---------- autodetección de endpoint ----------
    def detect(self):
        """Prueba variantes de URL y devuelve (working_base_url, diagnóstico)."""
        errors = []
        for cand in _candidate_urls(self.base_url):
            try:
                status, data = _http_json(f"{cand}/models", headers=self._headers(),
                                          timeout=min(self.timeout, 10))
            except LLMUnavailable as e:
                errors.append(str(e))
                continue
            if status in (401, 403):
                return cand, {"reachable": True, "authenticated": False,
                              "errors": [f"HTTP {status}"], "url": cand}
            if status == 200:
                return cand, {"reachable": True, "authenticated": bool(self.api_key),
                              "errors": [], "url": cand, "data": data}
            errors.append(f"HTTP {status} en {cand}")
        return None, {"reachable": False, "authenticated": False, "errors": errors}

    def list_models(self):
        base, diag = self.detect()
        if not base:
            raise LLMUnavailable(f"{self.name}: sin endpoints accesibles. " + " | ".join(diag.get("errors", [])[:2]))
        if not diag.get("authenticated") and diag.get("errors"):
            raise LLMAuthError(f"{self.name}: HTTP {diag['errors'][0]} — revisá la clave en config.local.json")
        data = diag.get("data") or {}
        models = [m.get("id") for m in (data.get("data") or []) if isinstance(m, dict) and m.get("id")]
        if not models and isinstance(data, list):
            models = [m.get("id") for m in data if isinstance(m, dict) and m.get("id")]
        self.base_url = base
        return models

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
        models = models if models is not None else self.list_models()
        for pref in self.preferred:
            if pref in models:
                return pref
        free = self.free_models(models)
        if not free:
            raise LLMUnavailable(
                f"{self.name}: no hay modelos gratuitos disponibles; WORKER nunca usa modelos pagos sin autorización.")
        return free[0]

class FreeLLMClient:
    """Fachada con cadena de proveedores: FreeLLMAPI (primario) → FCC (alternativo).

    Mantiene la interfaz usada por WORKER: diagnose / available / chat / begin_cycle.
    Si el primario cae o devuelve 401, usa el alternativo si está configurado
    (FCC compatible OpenAI). Sin proveedores funcionando, opera en modo
    plantillas locales y el panel lo muestra como desconectado.
    """

    def __init__(self, config, db=None, guard=None):
        root = config if isinstance(config, dict) else {}
        primary = root.get("freellmapi") or {}
        fcc = root.get("fcc") or {}
        self.providers = [
            ProviderClient("freellmapi", primary.get("base_url") or "http://127.0.0.1:3001/v1",
                           primary.get("api_key") or "",
                           primary.get("preferred_models") or [],
                           primary.get("timeout_seconds", 60)),
        ]
        if fcc.get("enabled"):
            self.providers.append(
                ProviderClient("fcc", fcc.get("base_url") or "http://127.0.0.1:3002/v1",
                               fcc.get("api_key") or "",
                               fcc.get("preferred_models") or [],
                               fcc.get("timeout_seconds", 60)))
        self.max_per_cycle = int(primary.get("max_consumption_per_cycle", 15))
        self._cycle_calls = 0
        self.db = db
        self.guard = guard

    # ---------------- consumo ----------------
    def begin_cycle(self):
        self._cycle_calls = 0

    def _authorize(self):
        if self.guard is not None:
            self.guard.authorize_llm_call()
        if self._cycle_calls >= self.max_per_cycle:
            raise LLMError(f"Límite de {self.max_per_cycle} llamadas por ciclo alcanzado.")
        self._cycle_calls += 1

    def _record_usage(self, provider, model, usage):
        if self.db is None:
            return
        usage = usage or {}
        self.db.execute(
            "INSERT INTO llm_usage(model, prompt_tokens, completion_tokens, calls) VALUES (?,?,?,1)",
            (f"{provider}:{model}", int(usage.get("prompt_tokens", 0) or 0),
             int(usage.get("completion_tokens", 0) or 0)))

    # ---------------- diagnóstico ----------------
    def diagnose(self):
        report = {"base_url": None, "reachable": False, "authenticated": False,
                  "models": [], "free_models": [], "selected_model": None,
                  "provider": None, "errors": [], "hint": None, "providers": []}
        for p in self.providers:
            entry = {"name": p.name}
            if p.breaker_open():
                entry.update({"reachable": False, "note": "en pausa (circuit breaker)"})
                report["providers"].append(entry)
                continue
            try:
                models = p.list_models()
                free = p.free_models(models)
                selected = p.select_model(models) if models else None
                entry.update({"reachable": True, "models": models,
                              "free_models": free, "selected_model": selected,
                              "authenticated": bool(p.api_key)})
                if not report["reachable"]:
                    report.update({"reachable": True, "authenticated": bool(p.api_key),
                                   "models": models, "free_models": free,
                                   "selected_model": selected, "provider": p.name,
                                   "base_url": p.base_url})
            except LLMAuthError as e:
                entry.update({"reachable": True, "authenticated": False, "error": str(e)})
                report["errors"].append(str(e))
            except LLMError as e:
                entry.update({"reachable": False, "error": str(e)})
                report["errors"].append(str(e))
            report["providers"].append(entry)
        auth_errors = [e for e in report["errors"] if "401" in e or "403" in e]
        if not report["reachable"] and auth_errors:
            report["hint"] = ("HTTP 401/403: la API key es inválida o falta. "
                              "Corregí 'freellmapi.api_key' en config.local.json o la variable "
                              "WORKER_LLM_API_KEY y ejecutá scripts/conectar.command. "
                              "Verificá las API Keys en tu instancia de FreeLLMAPI.")
        elif not report["reachable"]:
            report["hint"] = ("Ningún proveedor IA responde. Iniciá FreeLLMAPI en "
                              "http://127.0.0.1:3001 (scripts/conectar.command) o configurá FCC "
                              "en config.local.json. Mientras tanto WORKER opera con plantillas "
                              "locales.")
        elif report["errors"]:
            report["hint"] = "; ".join(report["errors"][:1])
        return report

    def available(self):
        try:
            r = self.diagnose()
            return r.get("reachable", False) and bool(r.get("selected_model"))
        except Exception:
            return False

    def select_model(self, models=None):
        for p in self.providers:
            try:
                return p.select_model(models)
            except LLMError:
                continue
        raise LLMUnavailable("Ningún proveedor tiene modelos gratuitos disponibles.")

    # ---------------- chat con recuperación ----------------
    def chat(self, messages, max_tokens=900, temperature=0.7, retries=3):
        self._authorize()
        last_err = None
        last_auth = None
        for p in self.providers:
            if p.breaker_open():
                continue
            try:
                model = p.select_model()
            except LLMAuthError as e:
                last_auth = e
                last_err = e
                continue
            except LLMError as e:
                last_err = e
                continue
            payload = {"model": model, "messages": messages,
                       "max_tokens": max_tokens, "temperature": temperature}
            for attempt in range(1, retries + 1):
                try:
                    status, data = _http_json(f"{p.base_url}/chat/completions",
                                              method="POST", headers=p._headers(),
                                              body=payload, timeout=p.timeout)
                except LLMUnavailable as e:
                    last_err = e
                    p._breaker_trip()
                    time.sleep(min(2 ** attempt, 8))
                    continue
                if status in (401, 403):
                    p._breaker_trip()
                    raise LLMAuthError(f"{p.name}: HTTP {status} — clave inválida o sin permisos.")
                if status == 429:
                    last_err = LLMError(f"{p.name}: HTTP 429 (límite del proveedor gratuito)")
                    time.sleep(min(2 ** attempt, 16))
                    continue
                if status >= 400:
                    p._breaker_trip()
                    last_err = LLMError(f"{p.name}: HTTP {status}: {json.dumps(data)[:200]}")
                    break  # pasa al siguiente proveedor
                content = None
                try:
                    content = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError, TypeError):
                    raise LLMError(f"{p.name}: respuesta inesperada: {json.dumps(data)[:300]}")
                p._breaker_ok()
                self._record_usage(p.name, model, data.get("usage"))
                return {"content": content, "model": f"{p.name}:{model}",
                        "usage": data.get("usage") or {}}
        if last_auth is not None:
            raise last_auth
        raise LLMUnavailable(f"IA no disponible tras intentar los proveedores configurados. Último error: {last_err}. WORKER sigue operativo con plantillas locales.")
