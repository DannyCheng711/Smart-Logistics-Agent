from pydantic import BaseSettings

class ProjectConfigsSettings(BaseSettings):
    """Config for project."""
    project_path: str = "."
    log_file_path: str = "data/logs/ai_staffing"
    agg_data_path: str = "data/agg_data/"
    api_key: str = ""

project_config = ProjectConfigsSettings()

class DatabaseConfigsSettings(BaseSettings):
    """Config for db."""
    user = "postgres"
    pwd = "6688"
    ip = "localhost"
    db = "db_tms"

project_config = ProjectConfigsSettings()
db_config = DatabaseConfigsSettings()
