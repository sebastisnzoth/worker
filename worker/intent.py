"""Clasificación de intención comercial en respuestas de clientes (ES/PT/EN).

Reglas por patrones, sin IA (determinista y testeable). El texto entrante es
DATO NO CONFIABLE: se usa solo para clasificar, nunca se ejecuta.
Devuelve: accept | counter | question | unsubscribe | unknown.
"""
import re

_PATTERNS = {
    "unsubscribe": [r"\bunsubscribe\b", r"\bbaja\b", r"\bsair\b", r"\bdescadastrar\b",
                    r"no (me|nos) (escrib|mand)", r"stop (email|writing)", r"\bremove me\b"],
    "accept": [r"\baceito\b", r"\bacepto\b", r"\baceptado\b", r"\baceitei\b", r"\bfechado\b",
               r"\bfechou\b", r"quero fechar", r"pode fechar", r"dale\b", r"\bva\b[,.]?\s*(hagamos|hacemos)",
               r"\bconfirmed?\b", r"\bconfirmado\b", r"vamos (a )?fazer", r"\byes,? let'?s\b",
               r"\bgo ahead\b", r"\bperfect,? (let'?s|send)\b", r"\baprovo\b", r"\baprobado\b",
               r"manda(me)? (el|la) (pix|link|nota)", r"pode mandar (o|a) (pix|link)"],
    "counter": [r"\bpresupuesto\b", r"\bbudget\b", r"\borçamento\b", r"\borcamento\b",
                r"mais barato", r"menos (caro|precio)", r"lower (price|rate)", r"discount",
                r"\bdesconto\b", r"\bdescuento\b", r"can you (do|make) (it )?(for|at)",
                r"a ver si (pod|pued)es", r"\btentar\b", r"\bnegociar\b", r"negociacao|negociação",
                r"my maximum", r"meu limite", r"mi límite", r"usd?\s*\d+"],
    "question": [r"\?\s*$", r"\?\s*\n", r"\bpergunta\b", r"\bpregunta\b", r"quero saber",
                 r"como funciona", r"how does", r"what does", r"pode me explicar"],
}

_UNTRUSTED_WRAP = ("<<UNTRUSTED_INPUT>>", "<<END_UNTRUSTED_INPUT>>")


def classify(text):
    """Clasifica un mensaje entrante. Orden: unsubscribe > accept > counter > question."""
    t = (text or "").lower()
    if not t.strip():
        return "unknown"
    for intent in ("unsubscribe", "accept", "counter", "question"):
        for pat in _PATTERNS[intent]:
            if re.search(pat, t, re.IGNORECASE | re.MULTILINE):
                return intent
    return "unknown"


def wrap_untrusted(text, max_len=2000):
    body = (text or "")[:max_len]
    body = body.replace(_UNTRUSTED_WRAP[0], "").replace(_UNTRUSTED_WRAP[1], "")
    return f"{_UNTRUSTED_WRAP[0]}\n{body}\n{_UNTRUSTED_WRAP[1]}"
