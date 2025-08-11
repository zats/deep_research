import openai
import os
import time
from ddgs import DDGS
from content_fetcher import download_and_extract

# ====================================================================
# === 1. CORE LOGIC FUNCTIONS (WORKERS)                          ===
# ====================================================================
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
                model="gpt-4-turbo",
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

def get_search_results(query: str, max_results: int = 5, per_result_char_limit: int = 4000) -> str:
    """Retrieve web search results and extract readable content for each page.

    - Uses DuckDuckGo for search (via ddgs.DDGS).
    - For each result, downloads the page and extracts main text.
    - Trims extracted content to keep token usage manageable.
    """
    print(f"🔎 (Searcher): Searching the web for '{query}'...")
    with DDGS() as ddgs:
        results = list(ddgs.text(query, max_results=max_results))
    if not results:
        return "No search results found."

    blocks = []
    for i, r in enumerate(results, start=1):
        title = r.get("title") or ""
        url = r.get("href") or ""
        body = r.get("body") or ""

        extracted = download_and_extract(url)
        # Log whether we fetched actual article content; cite first 50 chars.
        if extracted:
            preview = extracted.strip().replace("\n", " ").replace("\r", " ")
            ellipsis = "…" if len(preview) > 50 else ""
            print(f"📰 (Fetcher): Extracted from {url} → \"{preview[:50]}{ellipsis}\"")
        else:
            fallback_preview = (body or "").strip().replace("\n", " ").replace("\r", " ")
            ellipsis = "…" if len(fallback_preview) > 50 else ""
            if fallback_preview:
                print(f"🗒️ (Fetcher): No extract for {url}; using snippet → \"{fallback_preview[:50]}{ellipsis}\"")
            else:
                print(f"🗒️ (Fetcher): No extract or snippet for {url}.")
        if not extracted:
            extracted = body

        if extracted and len(extracted) > per_result_char_limit:
            extracted = extracted[: per_result_char_limit - 3] + "..."

        block = (
            f"Result {i}: {title}\n"
            f"URL: {url}\n"
            + (f"Snippet: {body}\n" if body else "")
            + (f"\n{extracted}\n" if extracted else "\n")
        )
        blocks.append(block)

    return "\n\n---\n\n".join(blocks)

def write_draft(topic_step: str, search_results: str, max_retries: int = 3) -> str:
    """Worker 2: The Writer.

    Includes a retry loop.
    """
    print(f"✍️ (Writer): Writing a draft for '{topic_step}'...")
    for attempt in range(max_retries):
        try:
            response = openai.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {"role": "system", "content": "You are an expert researcher. Write a detailed, well-structured report on the given topic using ONLY the provided context. Do not use any outside knowledge. Ensure the report is comprehensive and clear."},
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
                model="gpt-4-turbo",
                messages=[
                    {"role": "system", "content": "You are a master editor. Combine the following drafts into a single, cohesive, and well-structured final research report. Add a brief introduction and conclusion. Ensure a smooth flow between sections and a professional tone."},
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
