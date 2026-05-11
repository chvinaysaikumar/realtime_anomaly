"""
Database Utilities
Provides database connection management, pooling, and query execution
"""

import time
from typing import Optional, Any, Dict, List, Generator
from contextlib import contextmanager, asynccontextmanager
from sqlalchemy import create_engine, text, event, pool
from sqlalchemy.orm import sessionmaker, Session, scoped_session
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.exc import SQLAlchemyError, OperationalError
from sqlalchemy.pool import QueuePool, NullPool

from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.circuit_breaker import AsyncCircuitBreaker
from src.utilities.retry_decorator import retry

logger = get_logger(__name__)


class DatabaseManager:
    """
    Singleton database manager for connection pooling and session management
    """

    _instance: Optional['DatabaseManager'] = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not self._initialized:
            self.engine = None
            self.async_engine = None
            self.SessionLocal = None
            self.AsyncSessionLocal = None
            self._circuit_breaker = AsyncCircuitBreaker(
                failure_threshold=5,
                recovery_timeout=60,
                expected_exception=OperationalError
            )
            DatabaseManager._initialized = True

    def initialize(self, config) -> None:
        """
        Initialize database engines and session makers
        Args:
            config: Configuration object with database settings
        """
        if self.engine is not None:
            logger.warning("Database already initialized")
            return

        # --- ADD THESE TWO DEBUG LINES ---
        print(f"DEBUG: SYNC CONNECT STRING: {config.database.connection_string}")
        print(f"DEBUG: ASYNC CONNECT STRING: {config.database.async_connection_string}")
        # ---------------------------------

        try:
            # Synchronous engine
            self.engine = create_engine(
                config.database.connection_string,
                poolclass=QueuePool,
                pool_size=config.database.pool_size,
                max_overflow=config.database.max_overflow,
                pool_timeout=config.database.pool_timeout,
                pool_recycle=config.database.pool_recycle,
                pool_pre_ping=True,  # Verify connections before using
                echo=config.database.echo,
                connect_args={
                    'connect_timeout': 10,
                    'options': '-c statement_timeout=30000'  # 30 second query timeout
                }
            )

            # Add event listeners
            self._setup_event_listeners(self.engine)

            # Create session maker
            self.SessionLocal = scoped_session(
                sessionmaker(
                    autocommit=False,
                    autoflush=False,
                    bind=self.engine
                )
            )

            # Async engine
            self.async_engine = create_async_engine(
                config.database.async_connection_string,
                poolclass=NullPool,
                pool_recycle=config.database.pool_recycle,
                pool_pre_ping=True,
                echo=config.database.echo
            )

            # Create async session maker
            self.AsyncSessionLocal = async_sessionmaker(
                self.async_engine,
                class_=AsyncSession,
                expire_on_commit=False
            )

            logger.info(
                "Database initialized successfully",
                extra={
                    'host': config.database.host,
                    'database': config.database.database,
                    'pool_size': config.database.pool_size
                }
            )

            # Test connection
            self._test_connection()

        except Exception as e:
            logger.error(f"Failed to initialize database: {str(e)}", exc_info=True)
            raise


    def _setup_event_listeners(self, engine) -> None:
        """Setup SQLAlchemy event listeners for monitoring"""

        @event.listens_for(engine, "connect")
        def receive_connect(dbapi_conn, connection_record):
            logger.debug("Database connection established")

        @event.listens_for(engine, "checkout")
        def receive_checkout(dbapi_conn, connection_record, connection_proxy):
            logger.debug("Connection checked out from pool")

        @event.listens_for(engine, "checkin")
        def receive_checkin(dbapi_conn, connection_record):
            logger.debug("Connection returned to pool")

    @retry(max_attempts=3, backoff_factor=2, exceptions=(OperationalError,))
    def _test_connection(self) -> None:
        """Test database connection"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                result.fetchone()
                logger.info("Database connection test successful")
        except Exception as e:
            logger.error(f"Database connection test failed: {str(e)}")
            raise

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Get a database session with automatic cleanup

        Yields:
            Session: SQLAlchemy session
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {str(e)}", exc_info=True)
            raise
        finally:
            session.close()

    @asynccontextmanager
    async def get_async_session(self):
        """
        Get an async database session with automatic cleanup

        Yields:
            AsyncSession: Async SQLAlchemy session
        """
        async with self.AsyncSessionLocal() as session:
            try:
                yield session
                await session.commit()
            except Exception as e:
                await session.rollback()
                logger.error(f"Async database session error: {str(e)}", exc_info=True)
                raise

    def close(self) -> None:
        """Close database connections"""
        if self.engine:
            self.engine.dispose()
            logger.info("Synchronous database engine disposed")

        if self.async_engine:
            # Async engine disposal should be done in async context
            logger.info("Async database engine marked for disposal")

    async def close_async(self) -> None:
        """Close async database connections"""
        if self.async_engine:
            await self.async_engine.dispose()
            logger.info("Async database engine disposed")

    def get_pool_status(self) -> Dict[str, Any]:
        """Get current connection pool status"""
        if not self.engine:
            return {}

        pool = self.engine.pool
        return {
            'size': pool.size(),
            'checked_in': pool.checkedin(),
            'checked_out': pool.checkedout(),
            'overflow': pool.overflow(),
            'total': pool.size() + pool.overflow()
        }


# Global database manager instance
_db_manager: Optional[DatabaseManager] = None


def get_database_manager() -> DatabaseManager:
    """
    Get or create the global database manager instance

    Returns:
        DatabaseManager: Global database manager
    """
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
        try:
            from config.config import get_config_instance
            config = get_config_instance()
            _db_manager.initialize(config)
        except Exception as e:
            logger.error(f"Failed to initialize database manager: {str(e)}")
            raise
    return _db_manager


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """
    Get a database session (convenience function)

    Yields:
        Session: SQLAlchemy session
    """
    db_manager = get_database_manager()
    with db_manager.get_session() as session:
        yield session


@asynccontextmanager
async def get_async_db_session():
    """
    Get an async database session (convenience function)

    Yields:
        AsyncSession: Async SQLAlchemy session
    """
    db_manager = get_database_manager()
    async with db_manager.get_async_session() as session:
        yield session


@log_performance(threshold_ms=100)
@retry(max_attempts=3, backoff_factor=2, exceptions=(OperationalError,))
def execute_query(
    query: str,
    params: Optional[Dict[str, Any]] = None,
    fetch_one: bool = False,
    fetch_all: bool = False
) -> Any:
    """
    Execute a SQL query with retry and performance logging

    Args:
        query: SQL query string
        params: Query parameters
        fetch_one: Fetch single result
        fetch_all: Fetch all results

    Returns:
        Query result or None
    """
    start_time = time.time()

    try:
        with get_db_session() as session:
            result = session.execute(text(query), params or {})

            if fetch_one:
                data = result.fetchone()
            elif fetch_all:
                data = result.fetchall()
            else:
                data = result

            duration_ms = (time.time() - start_time) * 1000

            logger.debug(
                "Query executed successfully",
                extra={
                    'query': query[:100],  # First 100 chars
                    'duration_ms': round(duration_ms, 2),
                    'params': params
                }
            )

            return data

    except Exception as e:
        logger.error(
            f"Query execution failed: {str(e)}",
            extra={'query': query[:100], 'params': params},
            exc_info=True
        )
        raise


@log_performance(threshold_ms=100)
@retry(max_attempts=3, backoff_factor=2, exceptions=(OperationalError,))
async def execute_async_query(
    query: str,
    params: Optional[Dict[str, Any]] = None,
    fetch_one: bool = False,
    fetch_all: bool = False
) -> Any:
    """
    Execute an async SQL query with retry and performance logging

    Args:
        query: SQL query string
        params: Query parameters
        fetch_one: Fetch single result
        fetch_all: Fetch all results

    Returns:
        Query result or None
    """
    start_time = time.time()

    try:
        async with get_async_db_session() as session:
            result = await session.execute(text(query), params or {})

            if fetch_one:
                data = result.fetchone()
            elif fetch_all:
                data = result.fetchall()
            else:
                data = result

            duration_ms = (time.time() - start_time) * 1000

            logger.debug(
                "Async query executed successfully",
                extra={
                    'query': query[:100],
                    'duration_ms': round(duration_ms, 2),
                    'params': params
                }
            )

            return data

    except Exception as e:
        logger.error(
            f"Async query execution failed: {str(e)}",
            extra={'query': query[:100], 'params': params},
            exc_info=True
        )
        raise


def execute_batch(queries: List[Dict[str, Any]]) -> List[Any]:
    """
    Execute multiple queries in a single transaction

    Args:
        queries: List of dicts with 'query' and 'params' keys

    Returns:
        List of results
    """
    results = []

    try:
        with get_db_session() as session:
            for query_info in queries:
                query = query_info.get('query')
                params = query_info.get('params', {})

                result = session.execute(text(query), params)
                results.append(result)

            logger.info(f"Batch execution completed: {len(queries)} queries")
            return results

    except Exception as e:
        logger.error(f"Batch execution failed: {str(e)}", exc_info=True)
        raise


async def execute_async_batch(queries: List[Dict[str, Any]]) -> List[Any]:
    """
    Execute multiple async queries in a single transaction

    Args:
        queries: List of dicts with 'query' and 'params' keys

    Returns:
        List of results
    """
    results = []

    try:
        async with get_async_db_session() as session:
            for query_info in queries:
                query = query_info.get('query')
                params = query_info.get('params', {})

                result = await session.execute(text(query), params)
                results.append(result)

            logger.info(f"Async batch execution completed: {len(queries)} queries")
            return results

    except Exception as e:
        logger.error(f"Async batch execution failed: {str(e)}", exc_info=True)
        raise


def health_check() -> Dict[str, Any]:
    """
    Check database health and connection pool status

    Returns:
        Dict with health status
    """
    try:
        db_manager = get_database_manager()

        # Test connection
        start_time = time.time()
        with get_db_session() as session:
            session.execute(text("SELECT 1"))
        response_time_ms = (time.time() - start_time) * 1000

        # Get pool status
        pool_status = db_manager.get_pool_status()

        health_status = {
            'status': 'healthy',
            'response_time_ms': round(response_time_ms, 2),
            'pool': pool_status,
            'timestamp': time.time()
        }

        logger.info("Database health check passed", extra=health_status)
        return health_status

    except Exception as e:
        health_status = {
            'status': 'unhealthy',
            'error': str(e),
            'timestamp': time.time()
        }
        logger.error("Database health check failed", extra=health_status)
        return health_status


if __name__ == "__main__":
    # Test database utilities
    try:
        from config.config import get_config_instance

        config = get_config_instance()
        db_manager = DatabaseManager()
        db_manager.initialize(config)

        # Test synchronous query
        result = execute_query("SELECT 1 as test", fetch_one=True)
        print(f"✅ Sync query result: {result}")

        # Test health check
        health = health_check()
        print(f"✅ Health check: {health}")

        # Test pool status
        pool_status = db_manager.get_pool_status()
        print(f"✅ Pool status: {pool_status}")

        print("✅ Database utilities test completed")

    except Exception as e:
        print(f"❌ Database utilities test failed: {str(e)}")
        raise

