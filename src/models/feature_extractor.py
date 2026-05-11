# models/feature_extractor.py
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

class FeatureExtractor:
    """
    Preprocess raw packet/network features for ML models
    """

    def __init__(self, categorical_cols=None, numeric_cols=None):
        self.categorical_cols = categorical_cols or ['proto', 'service', 'state']
        self.numeric_cols = numeric_cols  # Will set later based on input features
        self.pipeline: Pipeline = None

    def fit(self, df: pd.DataFrame):
        if self.numeric_cols is None:
            self.numeric_cols = [col for col in df.columns if col not in self.categorical_cols + ['label', 'attack_cat']]

        self.pipeline = ColumnTransformer(
            transformers=[
                ('num', StandardScaler(), self.numeric_cols),
                ('cat', OneHotEncoder(handle_unknown='ignore'), self.categorical_cols)
            ]
        )

        self.pipeline.fit(df)
        return self

    def transform(self, df: pd.DataFrame) -> np.ndarray:
        if self.pipeline is None:
            raise RuntimeError("FeatureExtractor must be fitted before calling transform")
        return self.pipeline.transform(df)

    def fit_transform(self, df: pd.DataFrame) -> np.ndarray:
        return self.fit(df).transform(df)
