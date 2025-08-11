from langgraph.graph import StateGraph, END
from state import ResearchState
from workers import planner_node, research_step_node, editor_node

# 1. Define the StateGraph
# This is the graph that will orchestrate our research agents.
workflow = StateGraph(ResearchState)

# 2. Add the Nodes to the Graph
# Each node represents a worker our agent can call.
workflow.add_node("planner", planner_node)
workflow.add_node("research_step", research_step_node)
workflow.add_node("editor", editor_node)

# 3. Define the Edges of the Graph
# This defines the flow of control, connecting the nodes in a specific sequence.
workflow.set_entry_point("planner")
workflow.add_edge("planner", "research_step")
workflow.add_edge("research_step", "editor")
workflow.add_edge("editor", END) # The END node signifies the completion of the workflow.

# 4. Compile the Graph
# This creates a runnable application from the defined workflow.
app = workflow.compile()

# 5. Visualize the Graph (Optional)
# This is a non-critical step for debugging and understanding the agent's flow.
# We wrap it in a try/except block so that a failure here does not prevent
# the main research report from being generated.
try:
    # You need to have Pillow installed: pip install Pillow
    png_file = "/private/tmp/open_deep_research/mine/research_agent_graph.png"
    app.get_graph().draw_mermaid_png(output_file_path=png_file)
    print(f"Graph visualization saved to {png_file}")
except Exception:
    # Silently pass if visualization fails. This can happen if
    # Pillow or other dependencies are not installed.
    pass