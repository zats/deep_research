import re
import openai
import os
import time
import json
from ddgs import DDGS
from content_fetcher import download_and_extract

# ====================================================================
# === 1. CORE LOGIC FUNCTIONS (WORKERS)                          ===
# ====================================================================

# === Prompt helpers ===
SUMMARIZE_WEBPAGE_PROMPT = (
    "You are tasked with summarizing the raw content of a webpage retrieved from a web search. "
    "Your goal is to create a concise summary that preserves the most important information from the original page. "
    "Return strict JSON with keys 'summary' and 'key_excerpts' (a list of up to 5 short quotes)."
)

MODEL_NAME = "gpt-4-turbo"

def propose_search_queries(topic: str, max_queries: int = 5, max_retries: int = 3) -> list[str]:
    """Ask the model to propose diverse, high-precision search queries for the topic.

    Returns a list of query strings (one per line), capped at max_queries.
    """
    system = (
        "You are an expert at formulating web search queries for deep research. "
        "Propose diverse, high-precision queries that cover the topic comprehensively. "
        "Use synonyms, specific entities, and optional filters like site:.gov, site:.edu, filetype:pdf where helpful. "
        "Return one query per line and nothing else."
    )
    for attempt in range(max_retries):
        try:
            resp = openai.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"Topic: {topic}\nMax queries: {max_queries}"},
                ],
            )
            text = resp.choices[0].message.content or ""
            queries = [q.strip() for q in text.splitlines() if q.strip()]
            # Deduplicate and cap
            dedup = []
            seen = set()
            for q in queries:
                if q.lower() not in seen:
                    seen.add(q.lower())
                    dedup.append(q)
            return dedup[:max_queries] if dedup else [topic]
        except Exception as e:
            print(f"❌ Error in propose_search_queries: {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            else:
                return [topic]


def summarize_webpage(content: str, max_retries: int = 2) -> dict:
    """Summarize a webpage's extracted content into a JSON-friendly dict.

    Returns a dict with keys: summary (str), key_excerpts (list[str]).
    """
    if not content:
        return {"summary": "", "key_excerpts": []}
    # Light trim to manage tokens
    trimmed = content[:12000]
    system = SUMMARIZE_WEBPAGE_PROMPT
    user = f"<webpage_content>\n{trimmed}\n</webpage_content>\nReturn JSON only."
    for attempt in range(max_retries):
        try:
            resp = openai.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            text = resp.choices[0].message.content or ""
            # Attempt to parse JSON
            import json as _json
            # Sometimes models wrap in code fences
            import re
            m = re.search(r"\{[\s\S]*\}", text)
            raw = m.group(0) if m else text
            data = _json.loads(raw)
            summary = str(data.get("summary", ""))
            key_excerpts = data.get("key_excerpts", [])
            if isinstance(key_excerpts, str):
                key_excerpts = [e.strip() for e in key_excerpts.split("\n") if e.strip()]
            if not isinstance(key_excerpts, list):
                key_excerpts = []
            # Cap excerpts
            key_excerpts = key_excerpts[:5]
            return {"summary": summary, "key_excerpts": key_excerpts}
        except Exception as e:
            print(f"❌ Error in summarize_webpage (attempt {attempt+1}): {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            else:
                # Fallback to truncated content snippet
                snippet = (content[:800] + "...") if len(content) > 800 else content
                return {"summary": snippet, "key_excerpts": []}

# This version includes a retry mechanism for API calls to make the
# agent more resilient to temporary network or service issues.
# ====================================================================

def create_research_plan(topic: str, max_retries: int = 3) -> list[str]:
    """Worker 1: The Planner.

    Includes a retry loop to handle transient API errors.
    """
    print(f"🤖 (Planner): Creating a research plan for '{topic}'...")
    for attempt in range(max_retries):
        try:
            response = openai.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are an expert research planner. Create a list of 3-5 concise sub-topics to research for the main topic. Respond with a simple, comma-separated list and nothing else."},
                    {"role": "user", "content": f"Main topic: {topic}"}
                ]
            )
            plan_string = response.choices[0].message.content
            return [step.strip() for step in plan_string.split(',')]
        except Exception as e:
            print(f"❌ Error in create_research_plan (Attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(1) # Wait for 1 second before retrying
            else:
                raise # Re-raise the last exception if all retries fail

def get_search_results(topic: str, max_total_results: int = 8, results_per_query: int = 5, per_result_char_limit: int = 4000) -> str:
    """Deepen search: generate targeted queries, fetch pages, and summarize.

    Returns a structured text block with per-source summaries and a Sources list.
    """
    print(f"🔎 (Searcher): Generating queries for '{topic}'…")
    queries = propose_search_queries(topic, max_queries=5)
    print(f"🔎 (Searcher): Running {min(len(queries), 5)} queries…")

    seen_urls: set[str] = set()
    collected: list[dict] = []

    with DDGS() as ddgs:
        for q in queries:
            try:
                results = list(ddgs.text(q, max_results=results_per_query))
            except Exception as e:
                print(f"❌ DDGS error for query '{q}': {e}")
                results = []
            for r in results:
                url = r.get("href") or ""
                title = r.get("title") or ""
                body = r.get("body") or ""
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)

                extracted = download_and_extract(url)
                if not extracted:
                    extracted = body

                if extracted and len(extracted) > per_result_char_limit:
                    extracted = extracted[: per_result_char_limit - 3] + "..."

                summary_data = summarize_webpage(extracted or "")
                collected.append({
                    "title": title,
                    "url": url,
                    "summary": summary_data.get("summary", ""),
                    "key_excerpts": summary_data.get("key_excerpts", []),
                })

                if len(collected) >= max_total_results:
                    break
            if len(collected) >= max_total_results:
                break

    if not collected:
        return "No search results found."

    # Build structured text for downstream writing
    blocks: list[str] = []
    sources: list[str] = []
    for i, item in enumerate(collected, start=1):
        title = item.get("title") or f"Source {i}"
        url = item.get("url") or ""
        summary = item.get("summary") or ""
        excerpts = item.get("key_excerpts", []) or []
        block = "\n".join([
            f"Result {i}: {title}",
            f"URL: {url}",
            f"Summary: {summary}",
            ("Key Excerpts:\n- " + "\n- ".join(excerpts)) if excerpts else "",
        ]).strip()
        blocks.append(block)
        if url:
            sources.append(f"- [{title}]({url})")

    final_text = "\n\n---\n\n".join(blocks)
    if sources:
        final_text += "\n\n### Sources\n" + "\n".join(sources)
    return final_text

def write_draft(topic_step: str, search_results: str, max_retries: int = 3) -> str:
    """Worker 2: The Writer.

    Includes a retry loop.
    """
    print(f"✍️ (Writer): Writing a draft for '{topic_step}'...")
    for attempt in range(max_retries):
        try:
            response = openai.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are an expert researcher. Write a detailed, well-structured section on the given topic using ONLY the provided context. Use clear headings (##, ###), incorporate specific facts from the summaries, and include inline citations using [Title](URL) that refer to links present in the context. Prioritize accuracy, include relevant quotes from Key Excerpts, and do not invent sources or facts. Keep the language consistent with the user input."},
                    {"role": "user", "content": f"Topic: {topic_step}\n\nContext from web search:\n{search_results}"}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"❌ Error in write_draft (Attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            else:
                raise

def generate_final_report(main_topic: str, drafts: dict, max_retries: int = 3) -> str:
    """Worker 3: The Editor.

    Includes a retry loop.
    """
    print("📑 (Editor): Assembling the final report...")
    formatted_drafts = "\n\n".join(
        f"### Sub-topic: {topic}\n\n{draft_content}"
        for topic, draft_content in drafts.items()
    )
    for attempt in range(max_retries):
        try:
            response = openai.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are a master editor. Merge the drafts into a single, cohesive, and well-structured final research report with a brief introduction and conclusion. Ensure smooth flow, eliminate redundancy, and keep inline [Title](URL) citations intact. At the end, produce a single unified '### Sources' section that deduplicates and aggregates all links referenced across drafts. Write in the same language as the user messages."},
                    {"role": "user", "content": f"Main Research Topic: {main_topic}\n\nDrafts:\n{formatted_drafts}"}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"❌ Error in generate_final_report (Attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            else:
                raise

# ====================================================================
# === 2. GRAPH NODE FUNCTIONS                                    ===
# ====================================================================

def planner_node(state: dict) -> dict:
    """The node that runs the planner worker."""
    plan = create_research_plan(state["topic"])
    return {"plan": plan}

def research_step_node(state: dict) -> dict:
    """The node that runs the research and writing for each step."""
    drafts = {}
    for step in state["plan"]:
        print(f"\n--- Executing Step: {step} ---")
        search_results = get_search_results(step)
        draft = write_draft(step, search_results)
        drafts[step] = draft
        print(f"✅ Draft completed for: {step}")
    return {"drafts": drafts}

def editor_node(state: dict) -> dict:
    """The node that runs the editor worker to create the final report."""
    final_report = generate_final_report(state["topic"], state["drafts"])
    return {"final_report": final_report}
