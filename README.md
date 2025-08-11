# Open Deep Research - Mine

This project is a standalone research agent that uses OpenAI's GPT-4 to generate a research report on a given topic.

## Prerequisites

- Python 3.8+
- An OpenAI API key
- Internet connection (web search uses DuckDuckGo)

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/your-username/open_deep_research_mine.git
   cd open_deep_research_mine
   ```

2. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Set your OpenAI API key:
   ```bash
   export OPENAI_API_KEY='your-api-key'
   ```

## Usage

To run the research agent, simply run the `main.py` script:

```bash
python main.py
```

The script will prompt you for a research topic. After you enter a topic, the agent will generate a report and save it as `final_report.md` in the project directory.
