"""Function-calling tool definitions for the Bernorix Agent.

Each tool is defined as a dict matching the OpenAI/Anthropic tool schema
so it can be injected directly into the LLM API call.
"""

from typing import Any, Dict, List

RUN_QUANTITATIVE_ANALYSIS: Dict[str, Any] = {
    "name": "run_quantitative_analysis",
    "description": (
        "Executes a statistical analysis (PLS-SEM, CB-SEM, EFA, CFA, or "
        "descriptive) using the Analyx Core engine. "
        "DO NOT calculate p-values, coefficients, or fit indices yourself. "
        "ALWAYS use this tool for any quantitative computation."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "method": {
                "type": "string",
                "enum": [
                    "pls_sem",
                    "cb_sem",
                    "efa",
                    "cfa",
                    "descriptive",
                ],
                "description": "The statistical method to apply.",
            },
            "model_syntax": {
                "type": "string",
                "description": (
                    "lavaan/R-style syntax. "
                    "Regression: 'DV ~ IV1 + IV2'. "
                    "Latent: 'F1 =~ ind1 + ind2 + ind3'. "
                    "Covariance: 'v1 ~~ v2'."
                ),
            },
            "data_file_path": {
                "type": "string",
                "description": "Absolute path to the cleaned CSV/Excel/Parquet data file.",
            },
            "options": {
                "type": "object",
                "description": "Optional engine parameters (construct maps, bootstrap settings, etc.).",
                "properties": {
                    "constructs": {
                        "type": "object",
                        "description": "For PLS-SEM: mapping of latent variable names to indicator columns.",
                        "additionalProperties": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "structure": {
                        "type": "object",
                        "description": "For PLS-SEM: mapping of dependent constructs to lists of predictors.",
                        "additionalProperties": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "n_factors": {
                        "type": "integer",
                        "description": "For CB-SEM: number of latent factors.",
                    },
                    "indicator_map": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "For CB-SEM: factor assignment for each indicator.",
                    },
                },
            },
        },
        "required": ["method", "model_syntax", "data_file_path"],
    },
}

EXTRACT_PATH_DIAGRAM: Dict[str, Any] = {
    "name": "extract_path_diagram",
    "description": (
        "Generate an Abstract Logic JSON representation of a conceptual "
        "path diagram from the provided research context. "
        "Output ONLY the JSON object with nodes and edges — NEVER x/y coordinates. "
        "The frontend will auto-layout using Dagre."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "context": {
                "type": "string",
                "description": "The research context (literature excerpts) to extract variables and hypotheses from.",
            },
            "nodes": {
                "type": "array",
                "description": "List of variable nodes in the model.",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {
                            "type": "string",
                            "description": "Unique short identifier (e.g. 'IV1', 'DV').",
                        },
                        "label": {
                            "type": "string",
                            "description": "Human-readable name of the variable.",
                        },
                        "type": {
                            "type": "string",
                            "enum": [
                                "INDEPENDENT",
                                "MEDIATOR",
                                "DEPENDENT",
                                "CONTROL",
                            ],
                            "description": "Role of the variable in the model.",
                        },
                    },
                    "required": ["id", "label", "type"],
                },
            },
            "edges": {
                "type": "array",
                "description": "List of hypothesized causal paths.",
                "items": {
                    "type": "object",
                    "properties": {
                        "source_id": {
                            "type": "string",
                            "description": "ID of the source (predictor) node.",
                        },
                        "target_id": {
                            "type": "string",
                            "description": "ID of the target (outcome) node.",
                        },
                        "hypothesis_label": {
                            "type": "string",
                            "description": "Short label (e.g. 'H1', 'H2a').",
                        },
                    },
                    "required": ["source_id", "target_id", "hypothesis_label"],
                },
            },
        },
        "required": ["context", "nodes", "edges"],
    },
}

EXPORT_SYNTAX: Dict[str, Any] = {
    "name": "export_syntax",
    "description": (
        "Generate a reproducible syntax script (SPSS, R, or AMOS) from an "
        "AnalysisResult and the original model specification. "
        "Returns a downloadable syntax string for academic reproducibility."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "format": {
                "type": "string",
                "enum": ["spss", "r", "amos"],
                "description": "Target statistical software format.",
            },
            "method": {
                "type": "string",
                "enum": ["pls_sem", "cb_sem", "efa", "cfa", "descriptive"],
                "description": "The analysis method that was used.",
            },
            "model_syntax": {
                "type": "string",
                "description": "The lavaan syntax that was passed to the engine.",
            },
            "data_file_path": {
                "type": "string",
                "description": "Path to the data file used in the analysis.",
            },
            "coefficients": {
                "type": "object",
                "description": "The coefficients dict from the AnalysisResult.",
                "additionalProperties": {"type": "number"},
            },
        },
        "required": ["format", "method", "model_syntax"],
    },
}

ALL_TOOLS: List[Dict[str, Any]] = [
    RUN_QUANTITATIVE_ANALYSIS,
    EXTRACT_PATH_DIAGRAM,
    EXPORT_SYNTAX,
]
