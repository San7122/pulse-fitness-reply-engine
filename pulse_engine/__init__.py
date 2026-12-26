"""Deterministic, zero-provider-call reply engine for Pulse Fitness Nepal.

Public API is deliberately small: :class:`Engine` (reuse the index across
messages) or :func:`handle_message` (one-off), returning a :class:`Result`
whose ``lead_fields`` is a :class:`LeadFields`. Everything else in the
package is an implementation detail organised by pipeline stage.
"""
from .language import LanguageMode
from .leads import LeadFields
from .pipeline import Engine, Result, handle_message

__all__ = ["Engine", "LanguageMode", "LeadFields", "Result", "handle_message"]
