"""Router package.

Import router submodules directly from ``app.main`` so lightweight routes do
not eagerly load agent, LLM, or vector-store dependencies.
"""

__all__: list[str] = []
