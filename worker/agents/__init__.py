"""Registro de los 14 agentes especializados de WORKER."""
from .base import Agent
from .ceo import CEOAgent
from .scout import ScoutAgent
from .analyst import AnalystAgent
from .sales import SalesAgent
from .builder import BuilderAgent
from .creative import CreativeAgent
from .qa import QAAgent
from .delivery import DeliveryAgent
from .finance import FinanceAgent
from .support import SupportAgent
from .guardian import GuardianAgent
from .hunter import HunterAgent
from .mailer import MailerAgent
from .negotiator_agent import NegotiatorAgent

REGISTRY = {
    "CEO": CEOAgent,
    "SCOUT": ScoutAgent,
    "ANALYST": AnalystAgent,
    "SALES": SalesAgent,
    "BUILDER": BuilderAgent,
    "CREATIVE": CreativeAgent,
    "QA": QAAgent,
    "DELIVERY": DeliveryAgent,
    "FINANCE": FinanceAgent,
    "SUPPORT": SupportAgent,
    "GUARDIAN": GuardianAgent,
    "HUNTER": HunterAgent,
    "MAILER": MailerAgent,
    "NEGOTIATOR": NegotiatorAgent,
}
AGENT_META = [
    (cls.name, cls.role) for cls in REGISTRY.values()
]

__all__ = ["REGISTRY", "AGENT_META", "Agent"]
