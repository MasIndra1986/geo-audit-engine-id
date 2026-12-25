"""GEO Audit Engine for Indonesian SMEs.

Evidence-first, offline-capable audits of how clearly a public business
profile can be understood and cited by AI answer engines. The tool reports
observable gaps only; it never promises rankings, traffic, citations, or sales.
"""

__version__ = "0.1.0"

from .core import BusinessProfile, audit_profile, generate_questions, load_profile

__all__ = ["BusinessProfile", "audit_profile", "generate_questions", "load_profile", "__version__"]
