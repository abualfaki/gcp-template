"""
Example: How to add standardized logging to your pipeline steps.

This shows how to refactor an existing step to use PipelineLogger.
"""

from etl_mentor_incentives.utils.pipeline_logger import PipelineLogger
import pandas as pd


class ExamplePipelineStep:
    """Example showing proper logging usage."""
    
    def __init__(self, config):
        self.config = config
        # Create logger for this step
        self.logger = PipelineLogger(
            step_name="T1_TRANSFORM",
            run_id=f"t1_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}"
        )
    
    def execute(self):
        """Execute pipeline step with proper logging."""
        
        # 1. START: Log pipeline start with configuration
        self.logger.pipeline_start(
            environment=self.config.ENV,
            bucket=self.config.BUCKET
        )
        
        try:
            # 2. SECTIONS: Organize your logs
            self.logger.section("Loading Data")
            self.logger.info("Loading data from GCS", 
                           bucket=self.config.BUCKET,
                           path="raw/data.csv")
            
            df = self._load_data()
            self.logger.info(f"Loaded {len(df)} rows successfully")
            
            # 3. WARNINGS: Log non-critical issues
            self.logger.section("Data Validation")
            
            missing_emails = df['email'].isna().sum()
            if missing_emails > 0:
                self.logger.warning(
                    f"Found {missing_emails} rows with missing emails",
                    rows_affected=missing_emails,
                    total_rows=len(df)
                )
            
            # 4. PROGRESS: Show progress for long operations
            self.logger.section("Processing Records")
            
            for i, row in enumerate(df.itertuples(), 1):
                # Process row...
                if i % 100 == 0:  # Log every 100 rows
                    self.logger.progress(i, len(df), "records")
            
            # 5. ERRORS: Log critical issues (but continue if possible)
            try:
                self._risky_operation()
            except Exception as e:
                self.logger.error(
                    "Failed to perform optional enrichment",
                    exception=e,
                    step="enrichment"
                )
                # Continue pipeline even if optional step fails
            
            # 6. COMPLETE: Log completion with statistics
            stats = {
                'input_rows': len(df),
                'output_rows': len(df),
                'warnings': self.logger.warning_count,
                'errors': self.logger.error_count
            }
            
            self.logger.pipeline_complete(stats)
            
            return {'status': 'success', 'stats': stats}
            
        except Exception as e:
            # Critical error - log and re-raise
            self.logger.error(
                "Pipeline step failed with critical error",
                exception=e
            )
            self.logger.pipeline_complete()
            raise
    
    def _load_data(self):
        """Load data (example)."""
        return pd.DataFrame({'email': ['test@example.com', None, 'user@test.com']})
    
    def _risky_operation(self):
        """Optional operation that might fail."""
        pass


# EXPECTED OUTPUT IN CLOUD LOGGING:
"""
======================================================================
🚀 PIPELINE START: T1_TRANSFORM
   Run ID: t1_20251023_120000
   Configuration:
     environment: dev
     bucket: dev-12-dataship-csr
======================================================================

--- Loading Data ---
Loading data from GCS | bucket=dev-12-dataship-csr | path=raw/data.csv
Loaded 3 rows successfully

--- Data Validation ---
⚠️  WARNING: Found 1 rows with missing emails | rows_affected=1 | total_rows=3

--- Processing Records ---
Progress: 3/3 records (100.0%)

======================================================================
⚠️  PIPELINE COMPLETED WITH 1 WARNING(S): T1_TRANSFORM
   Run ID: t1_20251023_120000
   Warnings: 1
   Errors: 0
   Statistics:
     input_rows: 3
     output_rows: 3
     warnings: 1
     errors: 0
======================================================================
"""
