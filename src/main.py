import os
from graph import app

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