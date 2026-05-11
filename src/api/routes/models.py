"""
Models Routes
ML model information and metadata endpoints
"""
from fastapi import APIRouter, HTTPException, status, Query
import json
import asyncio
from typing import List, Optional
from datetime import datetime

from src.utilities.logging_setup import get_logger
from src.utilities.db_utils import execute_async_query

logger = get_logger(__name__)
router = APIRouter()


@router.get("/models")
async def get_models():
    """
    Get list of all ML models (Async Corrected)
    """
    try:
        query = """
                SELECT
                    model_name, model_version, model_type,
                    accuracy, precision_score, recall_score, f1_score,
                    is_active, deployed_at
                FROM model_metadata
                ORDER BY deployed_at DESC
                """
        results = await execute_async_query(query, fetch_all=True)

        models = []
        # --- FIX: Access row by integer index ---
        for row in results:
            models.append({
                'model_name': row[0],
                'model_version': row[1],
                'model_type': row[2],
                'metrics': {
                    'accuracy': float(row[3]) if row[3] is not None else None,
                    'precision': float(row[4]) if row[4] is not None else None,
                    'recall': float(row[5]) if row[5] is not None else None,
                    'f1_score': float(row[6]) if row[6] is not None else None
                },
                'is_active': row[7],
                'deployed_at': row[8].isoformat() if row[8] else None
            })
        # --- END FIX ---

        return {
            'models': models,
            'total': len(models)
        }

    except Exception as e:
        logger.error(f"Error fetching models: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            logger.error("CRITICAL: The 'model_metadata' table does not exist. Please run your database migrations.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'model_metadata' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch models"
        )


@router.get("/models/{model_name}")
async def get_model_details(model_name: str):
    """
    Get detailed information about a specific model (Async Corrected)
    """
    try:
        query = """
                SELECT
                    model_name, model_version, model_type,
                    training_date, accuracy, precision_score,
                    recall_score, f1_score, feature_names,
                    feature_count, model_path, model_size_bytes,
                    is_active, deployed_at, hyperparameters, metadata
                FROM model_metadata
                WHERE model_name = :model_name
                ORDER BY deployed_at DESC
                LIMIT 1
                """
        result = await execute_async_query(query, {'model_name': model_name}, fetch_one=True)

        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Model {model_name} not found"
            )

        # --- FIX: Access row by integer index ---
        hyperparameters_val = result[14]
        metadata_val = result[15]
        hyperparameters = hyperparameters_val if isinstance(hyperparameters_val, (dict, list)) else {}
        metadata = metadata_val if isinstance(metadata_val, (dict, list)) else {}

        return {
            'model_name': result[0],
            'model_version': result[1],
            'model_type': result[2],
            'training_date': result[3].isoformat() if result[3] else None,
            'metrics': {
                'accuracy': float(result[4]) if result[4] is not None else None,
                'precision': float(result[5]) if result[5] is not None else None,
                'recall': float(result[6]) if result[6] is not None else None,
                'f1_score': float(result[7]) if result[7] is not None else None
            },
            'features': {
                'names': result[8],
                'count': result[9]
            },
            'model_path': result[10],
            'model_size_bytes': result[11],
            'is_active': result[12],
            'deployed_at': result[13].isoformat() if result[13] else None,
            'hyperparameters': hyperparameters,
            'metadata': metadata
        }
        # --- END FIX ---

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching model {model_name}: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'model_metadata' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch model details"
        )


@router.get("/models/{model_name}/predictions")
async def get_model_predictions(model_name: str, limit: int = Query(100, ge=1, le=1000)):
    """
    Get recent predictions from a specific model (Async Corrected)
    """
    try:
        # This query assumes 'anomaly_detections' table exists and ml_predictions is JSONB
        # --- NOTE: This will fail if 'anomaly_detections' table doesn't exist ---
        query = """
                SELECT
                    detection_id, timestamp, anomaly_type,
                    confidence_score, ml_predictions
                FROM anomaly_detections
                WHERE ml_predictions ->> :model_name IS NOT NULL
                ORDER BY timestamp DESC
                LIMIT :limit
                """
        params = {'model_name': model_name, 'limit': limit}

        results = await execute_async_query(query, params, fetch_all=True)

        predictions = []
        # --- FIX: Access row by integer index ---
        for row in results:
            ml_predictions_val = row[4]
            ml_predictions = ml_predictions_val if isinstance(ml_predictions_val, (dict, list)) else {}

            predictions.append({
                'detection_id': row[0],
                'timestamp': row[1].isoformat() if row[1] else None,
                'anomaly_type': row[2],
                'confidence_score': float(row[3]) if row[3] is not None else 0.0,
                'ml_predictions': ml_predictions
            })
        # --- END FIX ---

        return {
            'model_name': model_name,
            'predictions': predictions,
            'count': len(predictions)
        }
    except Exception as e:
        logger.error(f"Error fetching predictions for model {model_name}: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'anomaly_detections' or 'model_metadata' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch model predictions"
        )