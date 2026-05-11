# features/feature_store.py

import pandas as pd
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from .feature_schema import FeatureSchema

class FeatureStore:
    """
    Centralized feature extractor and transformer
    """

    def __init__(self):
        self.schema = FeatureSchema()
        self.pipeline: Pipeline = None

    def build_pipeline(self, df: pd.DataFrame):
        """
        Build preprocessing pipeline for numeric and categorical features
        """
        self.pipeline = ColumnTransformer(
            transformers=[
                ('num', StandardScaler(), self.schema.numeric_features),
                ('cat', OneHotEncoder(handle_unknown='ignore'), self.schema.categorical_features)
            ]
        )
        self.pipeline.fit(df[self.schema.get_all_features()])
        return self.pipeline

    def transform(self, df: pd.DataFrame):
        """
        Transform input dataframe into ML-ready feature array
        """
        if self.pipeline is None:
            raise RuntimeError("Pipeline not built. Call build_pipeline() first.")
        return self.pipeline.transform(df[self.schema.get_all_features()])

    def fit_transform(self, df: pd.DataFrame):
        """
        Fit pipeline and transform dataframe in one step
        """
        self.build_pipeline(df)
        return self.transform(df)
