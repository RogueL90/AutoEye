"""Vehicle recovery and privacy review."""

from .agents import HANDLERS, public_demo
from .samples import EXAMPLES

STARTER_PROMPTS = {role: [example] for role, example in EXAMPLES.items()}

__all__ = ["HANDLERS", "public_demo", "STARTER_PROMPTS"]
