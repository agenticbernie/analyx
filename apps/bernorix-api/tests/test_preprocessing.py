import numpy as np
import pandas as pd
import pytest

from app.core.preprocessing.cleaner import (
    MissingValueStrategy,
    clean_dataframe as raw_clean,
)


@pytest.fixture
def sample_df() -> pd.DataFrame:
    np.random.seed(42)
    n = 100
    df = pd.DataFrame(
        {
            "likert5": np.random.randint(1, 6, n).astype(float),
            "likert7": np.random.randint(1, 8, n).astype(float),
            "normal": np.random.normal(50, 10, n),
            "skewed": np.random.exponential(1, n),
            "cat": np.random.choice(["A", "B", "C"], n),
        }
    )
    df.loc[::10, "likert5"] = np.nan
    df.loc[::20, "normal"] = np.nan
    return df


class TestCleanDataframe:
    def test_mean_imputation(self, sample_df):
        report, cleaned = raw_clean(
            sample_df, missing_strategy=MissingValueStrategy.MEAN_IMPUTATION
        )
        assert report.total_missing_cells > 0
        assert report.rows_removed == 0
        assert cleaned.isna().sum().sum() == 0
        assert report.cleaned_shape[0] == sample_df.shape[0]

    def test_listwise_deletion(self, sample_df):
        report, cleaned = raw_clean(
            sample_df, missing_strategy=MissingValueStrategy.LISTWISE_DELETION
        )
        assert report.rows_removed > 0
        assert cleaned.isna().sum().sum() == 0
        assert report.cleaned_shape[0] < sample_df.shape[0]

    def test_likert_detection(self, sample_df):
        report, _ = raw_clean(sample_df)
        assert "likert5" in report.likert_columns
        assert "likert7" in report.likert_columns
        assert "normal" not in report.likert_columns

    def test_normality(self, sample_df):
        report, _ = raw_clean(sample_df)
        var_names = {v.column: v for v in report.variables}
        assert var_names["normal"].normality_verdict == "normal"
        assert var_names["skewed"].normality_verdict == "non-normal"

    def test_per_variable_report(self, sample_df):
        report, _ = raw_clean(sample_df)
        assert len(report.variables) == sample_df.shape[1]
        for v in report.variables:
            assert v.total_rows == sample_df.shape[0]
            assert v.missing_pct >= 0.0

    def test_vif(self, sample_df):
        report, cleaned = raw_clean(sample_df)
        numeric_vars = [v for v in report.variables if v.vif is not None]
        assert len(numeric_vars) > 0
        for v in numeric_vars:
            assert v.vif >= 1.0

    def test_json_serialization(self, sample_df):
        report, _ = raw_clean(sample_df)
        j = report.model_dump(mode="json")
        assert "original_shape" in j
        assert "cleaned_df" not in j
        assert len(j["variables"]) == sample_df.shape[1]

    def test_empty_dataframe(self):
        df = pd.DataFrame({"a": []})
        report, cleaned = raw_clean(df)
        assert report.cleaned_shape[0] == 0

    def test_all_missing_column(self):
        df = pd.DataFrame({"x": [np.nan] * 10, "y": range(10)})
        report, cleaned = raw_clean(df, missing_strategy=MissingValueStrategy.MEAN_IMPUTATION)
        assert cleaned["x"].isna().sum() == 0
        assert cleaned["x"].iloc[0] == 0.0  # mean of all NaN → 0

    def test_non_numeric_column_preserved(self, sample_df):
        report, cleaned = raw_clean(sample_df)
        assert "cat" in cleaned.columns
        cat_var = [v for v in report.variables if v.column == "cat"][0]
        assert cat_var.normality_verdict is None
