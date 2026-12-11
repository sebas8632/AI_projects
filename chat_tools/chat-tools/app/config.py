from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    openai_api_key: str
    llm_model: str
    fx_base_url: str = "https://open.er-api.com/v6"
    max_tool_iterations: int = 5

settings = Settings()