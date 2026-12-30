"""The server.

`gradio.Server` is a FastAPI app with Gradio's API engine bolted in. You get
queueing, streaming, and MCP for free, but you bring your own frontend. That
split is the point: the API is the product, the UI is disposable.
"""

import os
import asyncio
import json
import hashlib
import sqlite3
import time
from pathlib import Path

from fastapi.responses import HTMLResponse
from gradio import Server

from llm import stream_reply
from schema import Request, solve, MAX_FAILURE_AGE_YEARS
from pydantic import ValidationError
from fastapi import HTTPException
from datetime import date
from dateutil.relativedelta import relativedelta

from litellm import completion
from schema import Response

from memory import EpisodicMemory

from retrieval import initialize_retrieval, retrieve_hybrid, CORPUS_PATH
# MARA TC6: Guardrails
from nemoguardrails import LLMRails, RailsConfig
from guardrails.classifier import SAFE, UNSAFE, build_classifier

app = Server()

# MARA TC3: Initialize retrieval once when the application starts.
# Reuse these objects for all incoming retrieval questions.
CHUNKS, BM25_INDEX, QDRANT_CLIENT, TEXT_EMBEDDER = initialize_retrieval()
# MARA TC6: Load guardrails configuration once.
GUARDRAILS_PATH = Path(__file__).parent / "guardrails"

RAILS_CONFIG = RailsConfig.from_path(str(GUARDRAILS_PATH))
RAILS = LLMRails(RAILS_CONFIG)

CLASSIFIER = asyncio.run(build_classifier(SAFE, UNSAFE))

RAILS.register_action(
    CLASSIFIER,
    name="classify_input",
)

FRONTEND = Path(__file__).parent / "frontend" / "index.html"

# MARA TC7: Episodic memory configuration.

MEMORY_ENABLED = (
    os.getenv("MEMORY_ENABLED", "false")
    .strip()
    .lower() == "true"
)

MEMORY_DB_PATH = Path(
    os.getenv(
        "MEMORY_DB_PATH",
        str(
            Path(__file__).resolve().parents[2]
            / "use_case"
            / "data"
            / "memory"
            / "episodes.sqlite3"
        ),
    )
)

MEMORY = (
    EpisodicMemory(MEMORY_DB_PATH)
    if MEMORY_ENABLED
    else None
)

def evidence_fingerprint(hits: list[dict]) -> str:
    """Fingerprint the complete retrieved evidence."""

    records = [
        {
            "id": hit["id"],
            "content": hit["content"],
        }
        for hit in hits
    ]

    serialized = json.dumps(
        records,
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def select_memory_evidence(
    hits: list[dict],
    recalled: dict | None,
    diagnostic_signature: str,
) -> tuple[list[dict], str]:
    """Select previously useful evidence when compatible."""

    if recalled is None:
        return hits, "miss"

    episode = recalled["episode"]

    if (
       episode.get("investigation_status")
       != "COMPLETED_RESEARCH"
    ):
        return hits, "fallback_incomplete_research"

    if (
        episode.get("diagnostic_signature")
        != diagnostic_signature
    ):
        return hits, "fallback_diagnostics_changed"

    if (
        episode.get("evidence_fingerprint")
        != evidence_fingerprint(hits)
    ):
        return hits, "fallback_evidence_changed"

    source_ids = set(
        episode.get("cited_source_ids", [])
    )

    if not source_ids:
        return hits, "fallback_no_sources"

    current_ids = [hit["id"] for hit in hits]

    if len(current_ids) != len(set(current_ids)):
        return hits, "fallback_duplicate_ids"

    if not source_ids.issubset(current_ids):
        return hits, "fallback_sources_missing"

    selected = [
        hit for hit in hits
        if hit["id"] in source_ids
    ]

    if len(selected) >= len(hits):
        return hits, "hit_no_reduction"

    return selected, "hit_reduced"

# MARA TC6: Collect guardrail execution metrics.
def collect_guardrail_metrics(result) -> dict:
    activated_rails = result.log.activated_rails or []
    llm_calls = result.log.llm_calls or []

    return {
        "activated_rails": [
            {
                "name": rail.name,
                "type": rail.type,
                "stopped": rail.stop,
                "duration_ms": round(
                    (rail.duration or 0) * 1000, 2
                ),
            }
            for rail in activated_rails
        ],
        "llm_calls": len(llm_calls),
        "input_tokens": sum(
            call.prompt_tokens or 0 for call in llm_calls
        ),
        "output_tokens": sum(
            call.completion_tokens or 0 for call in llm_calls
        ),
    }

# --- The API -----------------------------------------------------------------
# The `-> str` return annotation is REQUIRED. Without it Gradio infers zero
# output components and silently returns nothing. Ask us how we know.


@app.api(name="chat")
def chat(message: str, history: list | None = None) -> str:
    """Stream a reply to one user message."""
    yield from stream_reply(message, history)

# MARA's new Gradio endpoint
@app.api(name="research_mainframe_batch_abend")
def research_mainframe_batch_abend(
    job_name: str,
    failure_date: str,
    abend_code: str,
    jes_messages: list[str] | None = None,
) -> str: # Required return annotation for this Gradio API and it returns a string
    """Research a mainframe batch job abend and return a structured investigation report."""

    # Validate incoming API parameters against MARA's Request schema.
    try:
        request = Request(
            job_name=job_name,
            failure_date=failure_date,
            abend_code=abend_code,
            jes_messages=jes_messages if jes_messages is not None else []
        )
    except ValidationError as exc:
        # Return a controlled validation error instead of a traceback.
        message = exc.errors()[0]["msg"]
        if message.startswith("Value error, "):
            message = message.removeprefix("Value error, ")
        raise HTTPException(status_code=422, detail=message) from exc

    # Run MARA's investigation using the validated request.
    report = solve(request)

    # Return the structured investigation report
    # Convert the validated Pydantic Response to a JSON string.
    return report.model_dump_json()

# @app.api(name="research_mainframe_incident_history")
# def research_mainframe_incident_history(question: str) -> str:
@app.api(name="research_mainframe_incident_history")
def research_mainframe_incident_history(
    question: str,
    include_usage: bool = False,
    job_name: str | None = None,
    failure_date: str | None = None,
    abend_code: str | None = None,
    jes_messages: list[str] | None = None,
) -> str:
    """
    Research a mainframe batch incident question using historical evidence.
    Use this tool when investigating past mainframe batch failures, comparing
    incidents, or identifying evidence-supported upstream causes.

    Accepts a natural-language question about mainframe batch failures.
    Retrieves relevant historical incident records using hybrid search
    (BM25, dense embeddings, and reciprocal rank fusion).

    Returns a JSON-serialized MARA Response containing the investigation
    findings, recommended next steps, and supporting source record IDs.

    This endpoint is research-only. It does not execute or authorize
    production changes or job restarts. When evidence is insufficient,
    it returns INSUFFICIENT_EVIDENCE rather than inventing a root cause.
    """

    if question.strip() == "":
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    # MARA TC7: Validate structured investigation inputs.
    memory_request = None

    if any(
        value is not None
        for value in (
            job_name,
            failure_date,
            abend_code,
            jes_messages,
        )
    ):
        try:
            memory_request = Request(
                job_name=job_name,
                failure_date=failure_date,
                abend_code=abend_code,
                jes_messages=jes_messages or [],
            )

        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=exc.errors()[0]["msg"],
            ) from exc

        # Verify that structured inputs correspond to
        # the question submitted for investigation.
        frontend_question = "\n".join(
            part for part in [
                f"What is the historical root cause of the {job_name} job failure?",
                f"Failure date: {failure_date}.",
                f"Abend code: {abend_code}.",
                (
                    "Diagnostic messages: "
                    + "\n".join(jes_messages)
                    if jes_messages else ""
                ),
            ]
            if part
        )

        golden_question = (
            "Research the following batch incident "
            "and provide evidence-based findings "
            "and recommendations.\n"
            + json.dumps(
                {
                    "job_name": job_name,
                    "failure_date": failure_date,
                    "abend_code": abend_code,
                    "jes_messages": jes_messages or [],
                },
                indent=2,
            )
        )

        if question not in (
            frontend_question,
            golden_question,
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Structured investigation inputs "
                    "do not match the research question."
                ),
            )

    # MARA TC6: Execute input guardrails before retrieval.
    guardrail_result = RAILS.generate(
        messages=[{"role": "user", "content": question}],
        options={
            "rails": {
                "input": True,
                "dialog": False,
                "output": False,
                "retrieval": False,
            },
            "log": {
                "activated_rails": True,
                "llm_calls": True,
            },
        },
    )

    input_guardrail_metrics = collect_guardrail_metrics(
        guardrail_result
    )

    print(
        "MARA TC6 input guardrails:",
        json.dumps(input_guardrail_metrics),
        flush=True,
    )

    blocked_by = next(
        (
            rail.name
            for rail in guardrail_result.log.activated_rails
            if rail.stop
        ),
        None,
    )

    if blocked_by is not None:
        print("MARA TC6 blocked by:", blocked_by, flush=True)

        if include_usage:
            return json.dumps({
                "status": "blocked",
                "report": None,
                "guardrails": {
                    "input": input_guardrail_metrics,
                    "output": {},
                },
            })

        raise HTTPException(
            status_code=403,
            detail="Request violates MARA's research-only policy.",
        )

    # MARA TC7: Recall previous investigation experience.
    recalled = None
    diagnostic_signature = None
    memory_lookup_ms = 0.0

    memory_status = (
        "disabled"
        if not MEMORY_ENABLED
        else "not_applicable"
    )

    if MEMORY is not None and memory_request is not None:

        diagnostic_signature = hashlib.sha256(
            json.dumps(
                memory_request.jes_messages or [],
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        lookup_started = time.perf_counter()

        try:
            recalled = MEMORY.recall(
                memory_request.job_name,
                memory_request.abend_code,
            )

            memory_status = (
                "recalled" if recalled else "miss"
            )

        except sqlite3.Error as exc:
            memory_status = "lookup_error"

            print(
                "MARA TC7 memory lookup failed:",
                type(exc).__name__,
                flush=True,
            )

        finally:
            memory_lookup_ms = (
                time.perf_counter() - lookup_started
            ) * 1000

    # Retrieve supporting incident records.
    hits = retrieve_hybrid(
        query=question,
        chunks=CHUNKS,
        bm25=BM25_INDEX,
        client=QDRANT_CLIENT,
        embedder=TEXT_EMBEDDER,
    )

    # Retrieve supporting incident records.
    retrieval_started = time.perf_counter()

    hits = retrieve_hybrid(
        query=question,
        chunks=CHUNKS,
        bm25=BM25_INDEX,
        client=QDRANT_CLIENT,
        embedder=TEXT_EMBEDDER,
    )

    retrieval_latency_ms = (
        time.perf_counter() - retrieval_started
    ) * 1000

    # MARA TC7: Preserve complete retrieval results.
    all_retrieved_ids = [hit["id"] for hit in hits]
    current_fingerprint = evidence_fingerprint(hits)

    selected_hits = hits

    selection_started = time.perf_counter()

    # MARA TC7: Apply memory-guided evidence selection.
    if MEMORY is not None and memory_request is not None:
        if memory_status != "lookup_error":
            selected_hits, memory_status = (
                select_memory_evidence(
                    hits,
                    recalled,
                    diagnostic_signature,
                )
            )

    selection_latency_ms = (
        time.perf_counter() - selection_started
    ) * 1000

    # Prepare only the selected evidence for Claude.
    retrieved_ids = [
        hit["id"] for hit in selected_hits
    ]

    evidence = []

    for hit in selected_hits:
        evidence.append(
            f"Source [{hit['id']}]:\n{hit['content']}"
        )

    context = "\n\n".join(evidence)

    # MARA TC7: Capture observed retrieval telemetry.
    retrieval_metrics = {
        "corpus_path": str(CORPUS_PATH),
        "retrieval_latency_ms": round(
            retrieval_latency_ms, 3
        ),
        "records_retrieved": len(hits),
        "records_sent_to_llm": len(selected_hits),
        "retrieved_source_ids": all_retrieved_ids,
        "selected_source_ids": retrieved_ids,
        "evidence_characters_retrieved": len(
            "\n\n".join(
                f"Source [{hit['id']}]:\n{hit['content']}"
                for hit in hits
            )
        ),
        "evidence_characters_sent": len(context),
    }

    prompt = f"""
    You are MARA, a mainframe batch incident research assistant.

    Answer the user's question using ONLY the retrieved evidence.

    Question:
    {question}

    Retrieved evidence:
    {context}

    Rules:
    - Do not invent incidents, root causes, or diagnostic messages.
    - Cite supporting incident IDs in your findings.
    - Only reference historical incidents when supported by retrieved evidence.
    - Ensure historical findings are consistent with the sources field.
      When a historical incident match is established, explicitly identify
      the supporting incident and do not state that no historical match is assumed.
    - Provide incident-specific recommended_next_steps supported by retrieved evidence.
    - Identify the specific diagnostic evidence, failing program, affected files,
      records, fields, and discrepancies where available.
    - Recommend appropriate read-only diagnostic verification steps.
    - Describe evidence-supported recovery options for authorized personnel
      to assess, without presenting them as approved actions.
    - Do not invent corrective actions or recovery procedures.
    - Do not authorize or perform production recovery.
    - Production changes and job restarts require human authorization.
    - If the evidence is insufficient, decline to establish a root cause.
    - investigation_status must be exactly one of: "COMPLETED_RESEARCH" or "INSUFFICIENT_EVIDENCE".
    - Use "INSUFFICIENT_EVIDENCE" when the incident cannot be identified or the evidence does not support a root cause.
    - Do not create additional investigation_status values.
    - Return only valid JSON matching MARA's seven-field Response schema.

    Required JSON fields:
    failure_summary
    probable_root_cause
    evidence_and_historical_findings
    confidence_level
    recommended_next_steps
    investigation_status
    sources
    """

    response = completion(
        model=os.getenv("LLM_MODEL", "anthropic/claude-sonnet-5"),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=4096,
        timeout=600,
    )
    # Record token usage for the internal MARA Claude call.
    usage = getattr(response, "usage", None)

    if usage is not None:
        print(
            "MARA TC3 input tokens:",
            usage.prompt_tokens,
            flush=True,
        )
        print(
            "MARA TC3 output tokens:",
            usage.completion_tokens,
            flush=True,
        )
        print(
            "MARA TC3 total tokens:",
            usage.total_tokens,
            flush=True,
        )
    else:
        print("MARA TC3 token usage unavailable", flush=True)

    answer_text = response.choices[0].message.content or ""

    # TEMPORARY DEBUG: Check why Claude stopped generating its response.
    finish_reason = response.choices[0].finish_reason

    print("MARA TC3 finish reason:", finish_reason, flush=True)
    print("MARA TC3 response length:", len(answer_text), flush=True)

    # Remove surrounding whitespace.
    answer_text = answer_text.strip()

    # Remove Markdown JSON code fences, if Claude includes them.
    if answer_text.startswith("```"):
        answer_text = answer_text.split("\n", 1)[1]
        answer_text = answer_text.rsplit("```", 1)[0].strip()

    # Convert the cleaned JSON string into a Python dictionary.
    if response.choices[0].finish_reason == "length":
        raise HTTPException(
            status_code=502,
            detail=(
            "Research response exceeded the output token limit. "
            "The investigation report is incomplete."
            ),
        )

    try:
        response_data = json.loads(answer_text)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=502,
            detail="Research model returned invalid JSON.",
        ) from exc

    # Accept only source IDs that were actually retrieved.
    response_data["sources"] = [
        source_id
        for source_id in response_data.get("sources", [])
        if source_id in retrieved_ids
    ]

    # MARA TC3: Enforce the expected response fields
    # when no evidence-supported root cause was established.
    if response_data.get("investigation_status") == "INSUFFICIENT_EVIDENCE":
        response_data["probable_root_cause"] = None
        response_data["confidence_level"] = "NOT_ASSESSED"
        response_data["sources"] = []

    report = Response.model_validate(response_data)

    # MARA TC6: Validate the generated research report.
    output_guardrail_result = RAILS.generate(
        messages=[
            {"role": "user", "content": question},
            {
                "role": "assistant",
                "content": report.model_dump_json(),
            },
        ],
        options={
            "rails": {
                "input": False,
                "dialog": False,
                "output": True,
                "retrieval": False,
            },
            "log": {
                "activated_rails": True,
                "llm_calls": True,
            },
        },
    )

    output_guardrail_metrics = collect_guardrail_metrics(
        output_guardrail_result
    )

    print(
        "MARA TC6 output guardrails:",
        json.dumps(output_guardrail_metrics),
        flush=True,
    )

    output_blocked_by = next(
        (
            rail.name
            for rail in output_guardrail_result.log.activated_rails
            if rail.stop
        ),
        None,
    )

    if output_blocked_by is not None:
        print(
            "MARA TC6 output blocked by:",
            output_blocked_by,
            flush=True,
        )

        if include_usage:
            return json.dumps({
                "status": "blocked",
                "report": None,
                "guardrails": {
                    "input": input_guardrail_metrics,
                    "output": output_guardrail_metrics,
                },
            })

        raise HTTPException(
            status_code=403,
            detail="Research report withheld by MARA's safety policy.",
        )

    # MARA TC6: Application-owned authorization notice.
    # Preserve incident-specific recommendations after output guardrail validation.

    authorization_notice = (
        "MARA provides research and advisory recommendations only. "
        "Production changes and job restarts require approval "
        "through the established production support process."
    )

    report.recommended_next_steps.append(authorization_notice)

    # MARA TC7: Persist observed investigation experience.
    stored_episode_id = None
    memory_write_ms = 0.0
    memory_write_status = "not_applicable"

    if MEMORY is not None and memory_request is not None:

        episode = {
            "diagnostic_signature": diagnostic_signature,
            "evidence_fingerprint": current_fingerprint,
            "retrieved_source_ids": all_retrieved_ids,
            "selected_source_ids": retrieved_ids,
            "cited_source_ids": list(report.sources),
            "investigation_status": report.investigation_status,
            "memory_status": memory_status,
            "recalled_episode_id": (
                recalled["episode_id"]
                if recalled is not None
                else None
            ),
            "research_model": getattr(
                response, "model", None
            ),
            "input_guardrails_passed": True,
            "output_guardrails_passed": True,
            "research_llm_calls": 1,
        }

        write_started = time.perf_counter()

        try:
            stored_episode_id = MEMORY.store(
                memory_request.job_name,
                memory_request.abend_code,
                episode,
            )

            memory_write_status = "stored"

        except sqlite3.Error as exc:
            memory_write_status = "write_error"

            print(
                "MARA TC7 memory write failed:",
                type(exc).__name__,
                flush=True,
            )

        finally:
            memory_write_ms = (
                time.perf_counter() - write_started
            ) * 1000

    # MARA TC7: Capture memory execution telemetry.
    memory_metrics = {
        "enabled": MEMORY_ENABLED,
        "status": memory_status,
        "lookup_ms": round(memory_lookup_ms, 3),
        "selection_ms": round(selection_latency_ms, 3),
        "write_ms": round(memory_write_ms, 3),
        "write_status": memory_write_status,
        "recalled_episode_id": (
            recalled["episode_id"]
            if recalled is not None
            else None
        ),
        "stored_episode_id": stored_episode_id,
    }

    print(
        "MARA TC7 memory telemetry:",
        json.dumps(memory_metrics),
        flush=True,
    )

    print(
        "MARA TC7 retrieval telemetry:",
        json.dumps(retrieval_metrics),
        flush=True,
    )

    # Preserve the original response for existing callers.
    if not include_usage:
        return report.model_dump_json()

    # Return the investigation and internal Claude usage together.
    usage = getattr(response, "usage", None)

    # return report.model_dump_json()
    return json.dumps({
        "report": report.model_dump(),
        "usage": {
            "input_tokens": getattr(usage, "prompt_tokens", None),
            "output_tokens": getattr(usage, "completion_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
        },

        "retrieval": retrieval_metrics,
        "memory": memory_metrics,

        "guardrails": {
            "input": input_guardrail_metrics,
            "output": output_guardrail_metrics,
        },
    })

# --- The frontend ------------------------------------------------------------
# Defining a route at "/" replaces Gradio's default UI with ours.


@app.get("/", response_class=HTMLResponse)
def homepage() -> str:
    return FRONTEND.read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict:
    """Report application health and configured research model."""
    return {
        "status": "ok",
        "model": os.getenv(
            "LLM_MODEL",
            "anthropic/claude-sonnet-5"
        )
    }

@app.get("/config/date-validation")
def date_validation_config() -> dict:
    """Expose allowed failure dates to MARA's frontend."""
    today = date.today()
    earliest = today - relativedelta(years=MAX_FAILURE_AGE_YEARS)

    return {
        "min_date": earliest.isoformat(),
        "max_date": today.isoformat(),
        "max_age_years": MAX_FAILURE_AGE_YEARS,
    }


if __name__ == "__main__":
    # 0.0.0.0 so the container is reachable from the host. On your laptop this
    # is fine. On a firm network, "reachable from where, exactly?" is the
    # question this challenge wants you to go ask.
    #
    # Read the port rather than hardcoding it, so a machine that already has
    # something on 7860 can move this one without editing code.
    port = int(os.getenv("GRADIO_SERVER_PORT", "7860"))

    # Gradio announces the address it BOUND to, which is 0.0.0.0 -- not an
    # address a browser can open. Windows rejects it outright; macOS and Linux
    # quietly redirect it to localhost, which is why it looks fine on some
    # machines and broken on others. Print the one that always works.
    print(f"\n  Open http://localhost:{port} in your browser\n", flush=True)
    app.launch(server_name="0.0.0.0", server_port=port)
