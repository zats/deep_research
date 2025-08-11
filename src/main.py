import os
from graph import app

def _assert_playwright_ready() -> None:
    """Crash early if Playwright or its browsers are not ready.

    Attempts a minimal Chromium launch to confirm that the Playwright
    Python package is installed and that the Chromium browser binaries
    are available. Exits the program with a clear message on failure.
    """
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception:
        print("CRITICAL: Playwright Python package is not installed.")
        print("Install it with: pip install playwright && playwright install chromium")
        exit(1)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
    except Exception as e:
        print("CRITICAL: Playwright is installed but Chromium is unavailable or failed to launch.")
        print("Hint: run 'playwright install chromium' or ensure system deps are present.")
        print(f"Details: {e}")
        exit(1)

# --- Environment Setup ---
# A critical first step is to ensure the OpenAI API key is set.
# The script will exit immediately if it's not found.
if "OPENAI_API_KEY" not in os.environ:
    print("CRITICAL: OPENAI_API_KEY environment variable not set.")
    print("Please set it before running the script. E.g., export OPENAI_API_KEY='sk-ப்புகளை')")
    exit(1)

def main():
    """The main entry point for the research agent application."""
    print("--- Welcome to Your Personal Research Agent ---")
    # Crash early if Playwright is not fully available.
    _assert_playwright_ready()
    user_topic = input("What would you like to research today? ")

    if not user_topic:
        print("No topic entered. Exiting.")
        return

    # This is the initial state that kicks off the graph.
    initial_state = {"topic": user_topic}

    # We wrap the graph invocation in a try-except block to gracefully handle
    # any unexpected errors during the research process.
    try:
        print("\nInvoking the research agent...\n")
        # The 'invoke' method runs the graph from the entry point to the end.
        final_state = app.invoke(initial_state)

        report = final_state.get("final_report", "No report was generated.")

        print("\n\n========== FINAL REPORT ==========")
        print(report)

        # Save the final report to a file for easy access.
        output_filename = "final_report.md"
        with open(output_filename, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\n✅ Report saved to {output_filename}")

    except Exception as e:
        print(f"\n❌ An error occurred during the research process: {e}")

if __name__ == "__main__":
    main()
