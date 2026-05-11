import os
import json
import joblib
from pathlib import Path
from typing import Dict, Any, Optional, List
from src.utilities.logging_setup import get_logger

logger = get_logger(__name__)

# --- OPTIONAL IMPORTS START ---
# Wrap these in try/except so the app doesn't crash if they are missing or broken on Windows
try:
    import tensorflow as tf
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False
    logger.warning("TensorFlow not available. LSTM models will not load.")

try:
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    # logger.warning("ONNX Runtime not available. Autoencoder models will not load.")
# --- OPTIONAL IMPORTS END ---

class ModelLoader:
    """
    Load ML models and their corresponding preprocessing pipelines.
    """

    def __init__(self, base_path="models/pretrained"):
        self.base_path = Path(base_path)
        self.loaded_artifacts: Dict[str, Dict[str, Any]] = {}
        self.model_metadata: Dict[str, Dict[str, Any]] = {}
        logger.info(f"Model loader initialized with path: {self.base_path}")

    def load_model_artifacts(self, model_name: str) -> bool:
        """Loads model, pipeline, and metadata for a given model name."""
        try:
            model_dir = self.base_path / model_name
            if not model_dir.is_dir():
                # Quietly skip if directory doesn't exist (common for default configs)
                return False

            logger.info(f"Loading artifacts for model: {model_name}")
            model_obj: Optional[Any] = None
            pipeline_obj: Optional[Any] = None
            metadata: Optional[Dict[str, Any]] = {}

            # --- Load Metadata ---
            metadata_file = model_dir / 'metadata.json'
            if metadata_file.is_file():
                try:
                    with open(metadata_file, 'r') as f:
                        metadata = json.load(f)
                    self.model_metadata[model_name] = metadata
                except Exception as e:
                    logger.error(f"Failed to load metadata for {model_name}: {e}")

            # --- Load Pipeline ---
            pipeline_file = model_dir / 'pipeline.pkl'
            if pipeline_file.is_file():
                try:
                    pipeline_obj = joblib.load(pipeline_file)
                except Exception as e:
                    logger.error(f"Failed to load pipeline for {model_name}: {e}")

            # --- Load Model ---
            # Use metadata type if available, else guess based on name
            model_type = metadata.get('model_type', model_name)

            if 'isolation_forest' in model_type or 'iforest' in model_name:
                model_file = model_dir / 'model.pkl'
                if model_file.is_file():
                    model_obj = joblib.load(model_file)

            elif 'lstm' in model_type:
                if TF_AVAILABLE:
                    model_file = model_dir / 'model.h5'
                    if model_file.is_file():
                        model_obj = tf.keras.models.load_model(str(model_file))
                else:
                    logger.warning(f"Skipping LSTM {model_name}: TensorFlow not installed.")
                    return False

            elif 'autoencoder' in model_type:
                if ONNX_AVAILABLE:
                    model_file = model_dir / 'model.onnx'
                    if model_file.is_file():
                        model_obj = ort.InferenceSession(str(model_file))
                else:
                    logger.warning(f"Skipping Autoencoder {model_name}: ONNX Runtime not installed.")
                    return False

            if model_obj is not None:
                self.loaded_artifacts[model_name] = {
                    'model': model_obj,
                    'pipeline': pipeline_obj
                }
                logger.info(f"Successfully loaded {model_name}")
                return True
            else:
                logger.warning(f"Failed to load model object for {model_name}")
                return False

        except Exception as e:
            logger.error(f"Error loading {model_name}: {e}", exc_info=True)
            return False

    def load_all(self, model_names: List[str]):
        for name in model_names:
            self.load_model_artifacts(name)
        return self.loaded_artifacts

    def get_model(self, model_name: str) -> Optional[Any]:
        return self.loaded_artifacts.get(model_name, {}).get('model')

    def get_pipeline(self, model_name: str) -> Optional[Any]:
        return self.loaded_artifacts.get(model_name, {}).get('pipeline')

    def get_metadata(self, model_name: str) -> Dict[str, Any]:
        return self.model_metadata.get(model_name, {})

    def get_all_artifacts(self) -> Dict[str, Dict[str, Any]]:
        return self.loaded_artifacts

    def get_available_models(self) -> List[str]:
        return list(self.loaded_artifacts.keys())

