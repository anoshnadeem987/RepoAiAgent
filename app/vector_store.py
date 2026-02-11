import uuid
import logging
from qdrant_client import QdrantClient, models
from .config import QDRANT_COLLECTION_NAME, QDRANT_PATH, VECTOR_SIZE

logging.basicConfig(level=logging.INFO)

client = QdrantClient(path=QDRANT_PATH)

def ensure_collection():
    try:
        client.get_collection(QDRANT_COLLECTION_NAME)
    except Exception:
        client.create_collection(
            collection_name=QDRANT_COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=VECTOR_SIZE,
                distance=models.Distance.COSINE,
            ),
        )

ensure_collection()

def upsert_vectors(chunks):
    try:
        points = []

        for item in chunks:
            vec = item.get("vector")
            payload = item.get("payload")

            if not vec or not isinstance(vec, list):
                continue

            points.append(
                models.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vec,
                    payload=payload,
                )
            )

        if not points:
            return 0

        client.upsert(collection_name=QDRANT_COLLECTION_NAME, points=points)
        return len(points)

    except Exception as e:
        logging.error(f"Qdrant error: {e}")
        return 0


def query_points_for_repo(query_vec, repo=None, limit=5):
    search_filter = None

    if repo:
        search_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="repo",
                    match=models.MatchValue(value=repo)
                )
            ]
        )

    response = client.query_points(
        collection_name=QDRANT_COLLECTION_NAME,
        query=query_vec,
        limit=limit,
        query_filter=search_filter
    )
    return response.points


def get_collection_stats():
    info = client.get_collection(QDRANT_COLLECTION_NAME)
    return {
        "collection_name": QDRANT_COLLECTION_NAME,
        "total_points": info.points_count
    }
