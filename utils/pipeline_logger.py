"""
Pipeline Logger - Standardized logging for mentor incentives pipeline.

Provides consistent logging format across all pipeline steps with proper
severity levels (INFO/WARNING/ERROR) that are automatically captured by
Cloud Functions and visible in Cloud Logging.

Usage:
    from etl_mentor_incentives.utils.pipeline_logger import PipelineLogger
    
    logger = PipelineLogger("T1_TRANSFORM")
    logger.pipeline_start()
    logger.info("Processing data...")
    logger.warning("Missing optional field")
    logger.error("Failed to load file")
    logger.pipeline_complete()
"""
import logging
import sys
from typing import Any, Dict, Optional
from datetime import datetime


class PipelineLogger:
    """
    Standardized logger for pipeline steps.
    
    Automatically formats logs with proper prefixes and severity levels
    that Cloud Logging can filter and search.
    """
    
    def __init__(self, step_name: str, run_id: Optional[str] = None):
        """
        Initialize pipeline logger.
        
        Args:
            step_name: Name of the pipeline step (e.g., "T1_TRANSFORM", "MASTER_PIPELINE")
            run_id: Optional run ID for tracking related logs
        """
        self.step_name = step_name
        self.run_id = run_id or f"run_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        
        # Get or create logger for this step
        self.logger = logging.getLogger(f"pipeline.{step_name}")
        
        # Track warnings and errors
        self.warning_count = 0
        self.error_count = 0
        
        # Configure logging format if not already done
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
    
    def pipeline_start(self, **kwargs):
        """
        Log pipeline/step start with banner.
        
        Args:
            **kwargs: Additional context to log (e.g., environment, config)
        """
        self.logger.info("=" * 70)
        self.logger.info(f"🚀 PIPELINE START: {self.step_name}")
        self.logger.info(f"   Run ID: {self.run_id}")
        
        if kwargs:
            self.logger.info("   Configuration:")
            for key, value in kwargs.items():
                self.logger.info(f"     {key}: {value}")
        
        self.logger.info("=" * 70)
    
    def info(self, message: str, **kwargs):
        """
        Log informational message.
        
        Args:
            message: Log message
            **kwargs: Additional structured data
        """
        if kwargs:
            extra_info = " | ".join([f"{k}={v}" for k, v in kwargs.items()])
            self.logger.info(f"{message} | {extra_info}")
        else:
            self.logger.info(message)
    
    def warning(self, message: str, **kwargs):
        """
        Log warning message with WARNING prefix.
        
        Args:
            message: Warning message
            **kwargs: Additional structured data
        """
        self.warning_count += 1
        
        if kwargs:
            extra_info = " | ".join([f"{k}={v}" for k, v in kwargs.items()])
            self.logger.warning(f"⚠️  WARNING: {message} | {extra_info}")
        else:
            self.logger.warning(f"⚠️  WARNING: {message}")
    
    def error(self, message: str, exception: Optional[Exception] = None, **kwargs):
        """
        Log error message with ERROR prefix.
        
        Args:
            message: Error message
            exception: Optional exception object for traceback
            **kwargs: Additional structured data
        """
        self.error_count += 1
        
        if kwargs:
            extra_info = " | ".join([f"{k}={v}" for k, v in kwargs.items()])
            error_msg = f"❌ ERROR: {message} | {extra_info}"
        else:
            error_msg = f"❌ ERROR: {message}"
        
        if exception:
            self.logger.error(error_msg, exc_info=True)
        else:
            self.logger.error(error_msg)
    
    def pipeline_complete(self, stats: Optional[Dict[str, Any]] = None):
        """
        Log pipeline/step completion with status.
        
        Automatically includes warning/error counts and determines
        if pipeline completed successfully, with warnings, or with errors.
        
        Args:
            stats: Optional statistics to log (e.g., rows processed, duration)
        """
        self.logger.info("=" * 70)
        
        # Determine completion status
        if self.error_count > 0:
            status_icon = "❌"
            status_msg = f"PIPELINE COMPLETED WITH {self.error_count} ERROR(S)"
            self.logger.error(f"{status_icon} {status_msg}: {self.step_name}")
        elif self.warning_count > 0:
            status_icon = "⚠️"
            status_msg = f"PIPELINE COMPLETED WITH {self.warning_count} WARNING(S)"
            self.logger.warning(f"{status_icon} {status_msg}: {self.step_name}")
        else:
            status_icon = "✅"
            status_msg = "PIPELINE COMPLETED SUCCESSFULLY"
            self.logger.info(f"{status_icon} {status_msg}: {self.step_name}")
        
        self.logger.info(f"   Run ID: {self.run_id}")
        
        # Only display counts if they occurred
        if self.warning_count > 0:
            self.logger.info(f"   Warnings: {self.warning_count}")
        if self.error_count > 0:
            self.logger.info(f"   Errors: {self.error_count}")
        
        # Log statistics if provided
        if stats:
            self.logger.info("   Statistics:")
            for key, value in stats.items():
                self.logger.info(f"     {key}: {value}")
        
        self.logger.info("=" * 70)
    
    def section(self, title: str):
        """
        Log a section header for organizing logs.
        
        Args:
            title: Section title
        """
        self.logger.info("")
        self.logger.info(f"--- {title} ---")
    
    def progress(self, current: int, total: int, item_name: str = "items"):
        """
        Log progress indicator.
        
        Args:
            current: Current count
            total: Total count
            item_name: Name of items being processed
        """
        percentage = (current / total * 100) if total > 0 else 0
        self.logger.info(f"Progress: {current}/{total} {item_name} ({percentage:.1f}%)")


def get_pipeline_logger(step_name: str, run_id: Optional[str] = None) -> PipelineLogger:
    """
    Factory function to create pipeline logger.
    
    Args:
        step_name: Name of the pipeline step
        run_id: Optional run ID
        
    Returns:
        PipelineLogger instance
    """
    return PipelineLogger(step_name, run_id)
