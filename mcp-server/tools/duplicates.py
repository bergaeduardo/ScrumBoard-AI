from auth import make_client

SIMILARITY_THRESHOLD = 0.85


async def find_duplicates(title: str, top_k: int = 3) -> list[dict] | dict:
    try:
        async with make_client() as client:
            r = await client.post(
                "/tickets/find-duplicates",
                json={"title": title, "top_k": top_k},
            )
            r.raise_for_status()
            results = r.json()
            return [item for item in results if item.get("cosine_similarity", 0) >= SIMILARITY_THRESHOLD]
    except ValueError as e:
        return {"error": str(e), "code": "AUTH_ERROR"}
