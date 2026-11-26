
from app.ingest.qdrant_store import get_qdrant_client
from app.core.config import settings
from qdrant_client.models import Filter, FieldCondition, MatchValue

document_ids = [365, 438, 456, 496, 506, 523, 529]

client = get_qdrant_client()

print("Document ID | Qdrant vectors")
print("-" * 35)

for document_id in document_ids:
    result = client.count(
        collection_name=settings.QDRANT_COLLECTION,
        count_filter=Filter(
            must=[
                FieldCondition(
                    key="document_id",
                    match=MatchValue(value=document_id),
                )
            ]
        ),
        exact=True,
    )

    print(f"{document_id} | {result.count}")
