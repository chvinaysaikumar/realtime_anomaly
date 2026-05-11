"""
CORS Middleware
Cross-Origin Resource Sharing configuration
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def setup_cors(app: FastAPI, config):
    """
    Setup CORS middleware with configuration

    Args:
        app: FastAPI application
        config: Configuration object
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.security.cors_origins,
        allow_credentials=config.security.cors_allow_credentials,
        allow_methods=config.security.cors_allow_methods,
        allow_headers=config.security.cors_allow_headers,
    )

