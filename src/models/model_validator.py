# models/model_validator.py
import os
import json

class ModelValidator:
    """
    Validate model files, versions, and features
    """

    def __init__(self, base_path="models/pretrained"):
        self.base_path = base_path

    def validate_metadata(self, model_name):
        path = os.path.join(self.base_path, model_name, "metadata.json")
        if not os.path.exists(path):
            raise FileNotFoundError(f"Metadata for {model_name} not found at {path}")

        with open(path, "r") as f:
            metadata = json.load(f)

        required_keys = ["version", "training_date", "feature_names"]
        for key in required_keys:
            if key not in metadata:
                raise ValueError(f"Metadata for {model_name} missing key: {key}")

        return True

    def validate_model_files(self, model_name):
        if model_name == "isolation_forest":
            file_path = os.path.join(self.base_path, model_name, "model.pkl")
        elif model_name == "lstm":
            file_path = os.path.join(self.base_path, model_name, "model.h5")
        elif model_name == "autoencoder":
            file_path = os.path.join(self.base_path, model_name, "model.onnx")
        else:
            raise ValueError(f"Unknown model: {model_name}")

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"{model_name} model file not found at {file_path}")

        return True
