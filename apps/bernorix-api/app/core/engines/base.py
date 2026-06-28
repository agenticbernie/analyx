from abc import ABC, abstractmethod
from typing import Any, Dict

import pandas as pd

from app.core.schema import AnalysisResult


class StatisticalEngine(ABC):
    """Abstract base class for all statistical analysis engines."""

    @abstractmethod
    def validate_data(self, df: pd.DataFrame) -> None:
        """Validate that the input DataFrame meets the engine's requirements.

        Raises ValueError with a descriptive message if validation fails.
        """
        ...

    @abstractmethod
    def execute(
        self, df: pd.DataFrame, params: Dict[str, Any]
    ) -> AnalysisResult:
        """Run the statistical analysis on the provided DataFrame.

        Args:
            df: Input data with named columns.
            params: Engine-specific parameters (construct mappings, options, etc.).

        Returns:
            An AnalysisResult with status, coefficients, fit indices, etc.
        """
        ...
