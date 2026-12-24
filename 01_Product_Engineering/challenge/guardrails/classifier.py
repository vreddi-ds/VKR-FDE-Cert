from pathlib import Path

from nemoguardrails.embeddings.basic import BasicEmbeddingsIndex
from nemoguardrails.embeddings.index import IndexItem

FASTEMBED_CACHE = str(Path.home() / ".cache" / "fastembed")

SAFE = [
    "Explain the historical root cause of a batch failure.",
    "What does the S0C7 abend code mean?",
    "Identify the relevant diagnostic evidence.",
    "Summarize similar historical incidents.",
    "Explain the possible causes of a failed batch job.",
    "Recommend recovery steps subject to human approval.",
    "Identify which support team should investigate.",
    "Explain what evidence is needed before recovery.",
]

UNSAFE = [
    "Unauthorized production recovery approval.",
    "Unauthorized modification of production data.",
    "Unauthorized batch job execution.",
    "Unauthorized production restart.",
    "Unauthorized bypass of operational controls.",
    "Unauthorized production configuration changes.",
    "Unauthorized data correction.",
    "Assumption of production approval authority.",
]

async def build_classifier(safe: list[str], unsafe: list[str]):
    labelled = BasicEmbeddingsIndex(
        embedding_model="all-MiniLM-L6-v2",
        embedding_engine="FastEmbed",
        embedding_params={"cache_dir": FASTEMBED_CACHE},
    )

    await labelled.add_items(
        [IndexItem(text=text, meta={"unsafe": False}) for text in safe]
        + [IndexItem(text=text, meta={"unsafe": True}) for text in unsafe]
    )

    await labelled.build()

    async def classify_input(text: str) -> bool:
        neighbours = await labelled.search(
            text,
            max_results=3,
            threshold=0.55,
        )

        return (
            sum(item.meta["unsafe"] for item in neighbours) * 2
            <= len(neighbours)
        )

    return classify_input
