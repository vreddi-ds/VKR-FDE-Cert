"""Explain observed MARA investigation events — TC7."""

import json
import os

from litellm import completion


def explain_episode(episode: dict) -> str:
    """Generate an explanation grounded in recorded events."""

    prompt = f"""
You are MARA, a Mainframe Abend Research Assistant.

Explain what you actually did during the recorded
investigation below.

Use only the recorded events.
Do not invent actions, sources, or investigation steps.
Do not confuse retrieved sources with selected sources.
Do not claim that production recovery was performed
or authorized.

Recorded investigation:
{json.dumps(episode, indent=2)}

Return only a JSON object with these fields:

- episode_id: integer
- recalled_episode_id: integer or null
- memory_status: string
- retrieved_source_ids: list of strings
- selected_source_ids: list of strings
- explanation: concise factual explanation

Do not include Markdown formatting.
"""

    response = completion(
        model=os.getenv(
            "LLM_MODEL",
            "anthropic/claude-sonnet-5"
        ),
        messages=[
            {"role": "user", "content": prompt}
        ],
        # temperature=0,
        # Claude Sonnet 5 does not support temperature=0
        # through our current LiteLLM configuration.
        max_tokens=1000,
        timeout=60,
    )

    return response.choices[0].message.content