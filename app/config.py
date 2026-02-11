from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
REPOS_DIR = BASE_DIR / "repos"
REPOS_DIR.mkdir(exist_ok=True)
REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

QDRANT_PATH = str(BASE_DIR / "qdrant_storage")
QDRANT_COLLECTION_NAME = "repo_docs"

VECTOR_SIZE = 1024

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

# For embeddings, security_analyzer, main
from mistralai import Mistral
mistral_client = Mistral(api_key=MISTRAL_API_KEY) if MISTRAL_API_KEY else None

def get_github_token():
    return GITHUB_TOKEN or None
