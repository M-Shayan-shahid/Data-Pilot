"""
agents.py - LLM agents for Data Pilot.

Two modes, chosen automatically from the uploaded CSV:

  SALES mode (CSV has date, product, quantity and price columns)
    Supervisor -> Sales Agent / Profit Agent / Forecast Agent

  GENERAL mode (any other CSV, for example tips.csv or diamonds.csv)
    Supervisor -> Overview Agent / Compare Agent / Visual Agent

Each subagent has its own prompt and its own set of tools (the pandas
functions from tools.py and tools_general.py). graph.py connects these
pieces with LangGraph.
"""
import json
import os
import time

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

import tools as T
import tools_general as G

load_dotenv()

MAX_QUESTION_LENGTH = 500   # guardrail: reject very long inputs
MAX_TOOL_STEPS = 4          # guardrail: a subagent can call tools at most 4 times
MAX_HISTORY_MESSAGES = 6    # how much conversation history agents can see

OFF_TOPIC_MESSAGE = (
    "I can only help with questions about your uploaded data, such as summaries, "
    "comparisons, correlations, charts and forecasts. Please ask something about your data."
)


# ---------------------------------------------------------------
# 1. LLM SETUP (Groq)
# ---------------------------------------------------------------
def get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY is missing. Add it to the .env file.")
    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        temperature=0,
        max_retries=3,  # automatic retry if Groq has a temporary error
    )


# ---------------------------------------------------------------
# 2. HELPERS
# ---------------------------------------------------------------
def _dump(obj):
    """Convert a tool result to a JSON string (handles numpy numbers)."""
    return json.dumps(obj, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def _extract_charts(result):
    """Find a chart path inside a tool result string."""
    try:
        data = json.loads(result)
    except Exception:
        return []
    if isinstance(data, dict) and "chart_path" in data:
        return [data["chart_path"]]
    return []


def trim_history(history):
    return list(history or [])[-MAX_HISTORY_MESSAGES:]


def describe_sales(df):
    """Short description of a sales dataset so agents use valid products and months."""
    return (
        f"Columns: {list(df.columns)}\n"
        f"Products: {sorted(df['product'].unique())}\n"
        f"Months (YYYY-MM): {sorted(df['month'].unique())}\n"
        f"Date range: {df['date'].min().date()} to {df['date'].max().date()}\n"
        f"Has cost/profit data: {'profit' in df.columns}\n"
        f"Has category column: {'category' in df.columns}"
    )


def describe_general(df):
    """Short description of any dataset so agents use valid column names and values."""
    types = G.column_types(df)
    lines = [
        f"Rows: {len(df)}",
        f"Columns: {list(df.columns)}",
        f"Numeric columns: {types['numeric']}",
    ]
    categories = []
    for col in types["categorical"]:
        unique = df[col].nunique()
        if unique <= 12:
            categories.append(f"{col} = {sorted(df[col].dropna().astype(str).unique())}")
        else:
            categories.append(f"{col} ({unique} unique values)")
    lines.append("Categorical columns: " + ("; ".join(categories) if categories else "none"))
    small = [c for c in types["numeric"] if df[c].nunique() <= 10]
    if small:
        lines.append(f"Numeric columns with few distinct values (can be used as groups): {small}")
    if types["datetime"]:
        lines.append(f"Date columns: {types['datetime']}")
    return "\n".join(lines)


def describe_data(df, mode="sales"):
    return describe_general(df) if mode == "general" else describe_sales(df)


# ---------------------------------------------------------------
# 3. TOOLS (LangChain wrappers around the pandas functions)
# ---------------------------------------------------------------
def build_sales_tools(df, out_dir=None):
    @tool
    def top_products(n: int = 5, by: str = "revenue", month: str = "") -> str:
        """Rank the best selling products. 'by' must be revenue, quantity or profit.
        'month' is optional, in YYYY-MM format. Leave it empty for all time."""
        return _dump(T.top_products(df, n=n, by=by, month=month or None))

    @tool
    def revenue_summary(by: str = "month") -> str:
        """Revenue and quantity totals grouped by month, category or product."""
        return _dump(T.revenue_summary(df, by=by))

    @tool
    def profit_summary(month: str = "") -> str:
        """Total revenue, total profit, profit margin percent, best and worst product.
        'month' is optional, in YYYY-MM format. Leave it empty for all time."""
        return _dump(T.profit_summary(df, month=month or None))

    @tool
    def forecast_sales(days: int = 7, product: str = "", metric: str = "revenue") -> str:
        """Forecast the next 'days' days using a 14-day moving average.
        'metric' is revenue, quantity or profit. 'product' is optional (empty means all products)."""
        return _dump(T.forecast_sales(df, days=days, product=product or None, metric=metric))

    @tool
    def make_chart(kind: str = "top_products", product: str = "") -> str:
        """Create a chart image. 'kind' must be one of:
        top_products (bar chart of revenue by product),
        monthly_revenue (bar chart of revenue by month),
        revenue_pie (pie chart of revenue share by product),
        category_pie (pie chart of revenue share by category),
        profit_by_product (bar chart of profit by product),
        monthly_trend (line chart of revenue and profit by month),
        revenue_vs_profit (grouped bars of revenue and profit by month),
        weekday_sales (bar chart of revenue by day of week),
        forecast (line chart with a 7 day forecast).
        'product' is only used for the forecast chart and is optional."""
        return _dump(T.make_chart(df, kind=kind, product=product or None, out_dir=out_dir))

    return {t.name: t for t in [top_products, revenue_summary, profit_summary, forecast_sales, make_chart]}


def build_general_tools(df, out_dir=None):
    @tool
    def dataset_overview() -> str:
        """Overview of the dataset: rows, columns, column types, missing values,
        duplicate rows and summary statistics of every column."""
        return _dump(G.dataset_overview(df))

    @tool
    def column_stats(column: str, filter_column: str = "", filter_value: str = "") -> str:
        """Statistics of ONE column. Numeric column: mean, median, std, min, max, quartiles, skewness.
        Categorical column: counts and percentages of each value.
        Optional filter: filter_column and filter_value (for numeric columns use values like '>2' or '<=5')."""
        return _dump(G.column_stats(df, column, filter_column, filter_value))

    @tool
    def group_summary(group_by: str, metric: str = "", agg: str = "mean", top_n: int = 10,
                      filter_column: str = "", filter_value: str = "") -> str:
        """Compare groups. Calculates agg (mean, sum, median, count, min or max) of the numeric column
        'metric' for each value of 'group_by'. For counting rows per group use agg='count' and leave metric empty.
        Continuous numeric group_by columns are split into 5 ranges automatically.
        Optional filter: filter_column and filter_value (for numeric columns use values like '>2' or '<=5')."""
        return _dump(G.group_summary(df, group_by, metric, agg, top_n, filter_column, filter_value))

    @tool
    def correlation(column: str = "") -> str:
        """Correlations between numeric columns. Leave 'column' empty for the most correlated pairs,
        or give a numeric column name to see its correlation with all other numeric columns."""
        return _dump(G.correlation(df, column))

    @tool
    def find_outliers(column: str) -> str:
        """Find outliers in a numeric column using the IQR rule."""
        return _dump(G.find_outliers(df, column))

    @tool
    def make_chart(kind: str, x: str = "", y: str = "", hue: str = "") -> str:
        """Create a chart image. 'kind' must be one of:
        histogram (distribution of the numeric column x),
        box (spread of the numeric column y, optionally split by the category column x),
        scatter (relationship between the numeric columns x and y, optional category column hue),
        bar (average of the numeric column y for each value of the category column x),
        count_bar (number of rows for each value of the category column x),
        pie (share of each value of the category column x, or total of y if y is given),
        correlation_heatmap (correlations between all numeric columns, no columns needed)."""
        return _dump(G.make_general_chart(df, kind=kind, x=x, y=y, hue=hue, out_dir=out_dir))

    return {t.name: t for t in [dataset_overview, column_stats, group_summary, correlation,
                                find_outliers, make_chart]}


TOOL_BUILDERS = {"sales": build_sales_tools, "general": build_general_tools}


# ---------------------------------------------------------------
# 4. SUBAGENTS (each has its own prompt and its own tools)
# ---------------------------------------------------------------
SALES_RULES = """

RULES:
- Use ONLY numbers returned by your tools. Never invent or guess numbers.
- If a tool returns an error, explain the problem in simple words and mention the valid options.
- Do not assume a currency symbol unless the user mentions one.
- Keep the answer short (under 120 words), clear and friendly.
- If the user asks for a chart, call make_chart with the best matching kind and mention that the chart is shown below.
- Do not include image markdown or file paths in your answer. The app shows charts automatically.
- Leave the month empty unless the user clearly names a month. Without a month, tools cover all time.
- Never calculate your own forecasts or averages. Use the forecast_sales tool for any forecast.
- Use the conversation history to understand follow-up questions.
- The question may have several parts. Other specialist agents answer the parts outside your skills. Answer ONLY the part that matches your skills, call your tools for it, and never say that you lack a tool or cannot do the other parts."""

GENERAL_RULES = """

RULES:
- Use ONLY numbers returned by your tools. Never invent or guess numbers.
- Use the exact column names from the DATA INFO. Column names are not case sensitive.
- If a tool returns an error, explain the problem in simple words and mention the valid options.
- Do not assume units or a currency unless the user mentions them.
- Keep the answer short (under 120 words), clear and friendly.
- Correlation shows association, not causation. Say so when you report correlations.
- If the user asks for a chart, call make_chart with the best matching kind and mention that the chart is shown below.
- Do not include image markdown or file paths in your answer. The app shows charts automatically.
- Use the conversation history to understand follow-up questions.
- The question may have several parts. Other specialist agents answer the parts outside your skills. Answer ONLY the part that matches your skills, call your tools for it, and never say that you lack a tool or cannot do the other parts."""

RULES = {"sales": SALES_RULES, "general": GENERAL_RULES}

SUBAGENTS = {
    "sales": {
        "sales": {
            "tools": ["top_products", "revenue_summary", "make_chart"],
            "prompt": (
                "You are the Sales Agent of a business analyst team. You answer questions about "
                "best selling products, revenue and quantity sold, by month, product or category. "
                "You create sales charts: bar charts (top_products, monthly_revenue, weekday_sales) "
                "and pie charts (revenue_pie by product, category_pie by category)."
            ),
        },
        "profit": {
            "tools": ["profit_summary", "top_products", "make_chart"],
            "prompt": (
                "You are the Profit Agent of a business analyst team. You answer questions about "
                "total profit, profit margin and the most or least profitable products. "
                "Use top_products with by='profit' to rank products by profit. "
                "You create profit charts: profit_by_product, monthly_trend and revenue_vs_profit."
            ),
        },
        "forecast": {
            "tools": ["forecast_sales", "make_chart"],
            "prompt": (
                "You are the Forecast Agent of a business analyst team. You forecast future sales "
                "using a 14-day moving average. Always mention the method and that it is a simple "
                "estimate, not a guarantee. You can forecast revenue, quantity or profit using the "
                "metric parameter. You can also create a forecast chart (kind='forecast')."
            ),
        },
    },
    "general": {
        "overview": {
            "tools": ["dataset_overview", "column_stats", "find_outliers"],
            "prompt": (
                "You are the Overview Agent of a data analyst team. You describe the dataset: number of "
                "rows and columns, column types, missing values, duplicates, the statistics and distribution "
                "of one column, and outliers. Use dataset_overview for general questions and column_stats "
                "or find_outliers for questions about one column."
            ),
        },
        "compare": {
            "tools": ["group_summary", "correlation", "column_stats"],
            "prompt": (
                "You are the Compare Agent of a data analyst team. You compare groups (averages, totals, "
                "counts by category), find correlations between numeric columns, and answer filtered "
                "questions such as 'average tip for smokers'. Use group_summary for comparisons and "
                "correlation for relationships between numeric columns."
            ),
        },
        "visual": {
            "tools": ["make_chart"],
            "prompt": (
                "You are the Visual Agent of a data analyst team. You create charts. Always call make_chart "
                "with the best matching kind and the right columns. Then describe in one or two sentences "
                "what the chart shows (columns and chart type). You do not have numbers, so do not state any."
            ),
        },
    },
}

DEFAULT_AGENT = {"sales": "sales", "general": "overview"}


def agent_names(mode):
    return list(SUBAGENTS[mode])


def _invoke_with_tools(llm_with_tools, messages, tool_names, attempts=2):
    """Call the LLM, retrying once when Groq rejects a hallucinated tool call.

    Groq answers HTTP 400 ("tool_use_failed") instead of letting the model fix a tool name
    that is not in the request, so we retry with an explicit list of allowed tools.
    Returns None when the retry also fails; the caller can then ask for a tool-less answer.
    """
    for attempt in range(attempts):
        try:
            return llm_with_tools.invoke(messages)
        except Exception as e:
            if attempt == attempts - 1 or "tool_use_failed" not in str(e):
                raise
            correction = HumanMessage(content=(
                "Your previous tool call was rejected because that tool does not exist. "
                f"The only tools you may call are: {', '.join(tool_names)}. "
                "Retry using one of them, or answer without calling a tool."
            ))
            messages = messages + [correction]
    return None


def run_subagent(name, df, question, history=None, llm=None, mode="sales", out_dir=None):
    """Run one subagent: the LLM may call its tools several times, then writes the answer."""
    llm = llm or get_llm()
    config = SUBAGENTS[mode][name]
    all_tools = TOOL_BUILDERS[mode](df, out_dir)
    agent_tools = [all_tools[t] for t in config["tools"]]
    tools_by_name = {t.name: t for t in agent_tools}
    llm_with_tools = llm.bind_tools(agent_tools)

    system = config["prompt"] + RULES[mode] + "\n\nDATA INFO:\n" + describe_data(df, mode)
    if "make_chart" not in config["tools"]:
        # Chart requests belong to another agent: do not tempt this one to invent the tool.
        system += (
            "\n- You do not have a chart tool. Another agent draws charts; "
            "answer only the numeric part of the question."
        )
    messages = [SystemMessage(content=system)] + trim_history(history) + [HumanMessage(content=question)]
    charts = []

    for _ in range(MAX_TOOL_STEPS):
        reply = _invoke_with_tools(llm_with_tools, messages, list(tools_by_name))
        if reply is None:
            break
        messages.append(reply)
        if not reply.tool_calls:
            return {"text": reply.content, "charts": charts}

        for call in reply.tool_calls:
            tool_obj = tools_by_name.get(call["name"])
            if tool_obj is None:
                result = _dump({"error": f"Unknown tool: {call['name']}"})
            else:
                try:
                    result = tool_obj.invoke(call["args"])
                except Exception as e:
                    result = _dump({"error": f"Tool call failed: {e}"})
            charts.extend(_extract_charts(result))
            messages.append(ToolMessage(content=result, tool_call_id=call["id"], name=call["name"]))

    # The step limit was reached while tools still returned data: ask once more without tools
    # so the user gets a real answer instead of a generic failure.
    try:
        final = llm.invoke(messages)
        if final.content:
            return {"text": final.content, "charts": charts}
    except Exception:
        pass
    return {"text": "I could not finish this analysis. Please try a simpler question.", "charts": charts}


# ---------------------------------------------------------------
# 5. SUPERVISOR (decides which subagent should answer)
# ---------------------------------------------------------------
class Route(BaseModel):
    off_topic: bool = Field(
        description="True if the question is not about analysing the uploaded data."
    )
    agents: list[str] = Field(
        default_factory=list,
        description="Names of the subagents needed. Use only the names listed in the instructions.",
    )


SUPERVISOR_PROMPTS = {
    "sales": """You are the supervisor of a business analyst team. Read the user's question
and decide which subagents should answer it. Agent names: sales, profit, forecast.
- sales: top products, revenue, quantity sold, monthly trends, revenue charts, pie charts of revenue or categories, weekday sales
- profit: profit, profit margin, most or least profitable products, profit charts
- forecast: predictions, next week or month estimates, forecast charts
Set off_topic to true if the question is not about the sales data (for example general knowledge,
coding help, or personal chat). A question about a specific product or month is ALWAYS on topic,
even if that product or month may not exist in the data. Use the conversation history for follow-up questions such as
"what about Rose Perfume?".""",
    "general": """You are the supervisor of a data analyst team. Read the user's question
and decide which subagents should answer it. Agent names: overview, compare, visual.
- overview: dataset summary, number of rows and columns, column types, missing values, duplicates, statistics or distribution of ONE column, outliers
- compare: averages, totals or counts by group, comparing categories, correlations, relationships between numeric columns, filtered questions
- visual: any request to show, plot, draw or chart something (histogram, box plot, scatter plot, bar chart, pie chart, heatmap)
Use more than one agent only if the question needs it (for example 'which columns are correlated and show a chart' needs compare and visual).
Set off_topic to true if the question is not about the uploaded data (for example general knowledge,
coding help, or personal chat). A question about a column or value that may not exist in the data is ALWAYS on topic.
Use the conversation history for follow-up questions such as "and for smokers only?".""",
}


def route_question(question, df, history=None, llm=None, mode="sales"):
    llm = llm or get_llm()
    router = llm.with_structured_output(Route)
    messages = (
        [SystemMessage(content=SUPERVISOR_PROMPTS[mode] + "\n\nDATA INFO:\n" + describe_data(df, mode))]
        + trim_history(history)
        + [HumanMessage(content=question)]
    )
    try:
        route = router.invoke(messages)
        if route is None:
            raise ValueError("Empty route")
        if route.off_topic:
            return {"off_topic": True, "agents": []}
        valid = agent_names(mode)
        agents = [a for a in dict.fromkeys(route.agents) if a in valid]  # remove duplicates and unknown names
        return {"off_topic": False, "agents": agents or [DEFAULT_AGENT[mode]]}
    except Exception:
        # Fallback: if routing fails, use the default agent instead of crashing
        return {"off_topic": False, "agents": [DEFAULT_AGENT[mode]]}


# ---------------------------------------------------------------
# 6. GUARDRAIL + COMBINING ANSWERS
# ---------------------------------------------------------------
def check_input(question):
    """Input guardrail. Returns (is_ok, message)."""
    if not question or not question.strip():
        return False, "Please type a question about your data."
    if len(question) > MAX_QUESTION_LENGTH:
        return False, f"Your question is too long. Please keep it under {MAX_QUESTION_LENGTH} characters."
    return True, ""


def combine_answers(question, outputs, llm=None):
    """Merge answers from several subagents into one clear answer."""
    if len(outputs) == 1:
        return outputs[0]["text"]
    llm = llm or get_llm()
    parts = "\n\n".join(f"[{o['agent']} agent]\n{o['text']}" for o in outputs)
    reply = llm.invoke([
        SystemMessage(content=(
            "Combine the answers from the specialist agents into ONE clear answer for the user. "
            "Each agent answered only its own part of the question, so merge the parts together. "
            "Do not add new numbers and do not mention missing tools or parts. Keep it under 150 words."
        )),
        HumanMessage(content=f"User question: {question}\n\nAgent answers:\n{parts}"),
    ])
    return reply.content


def answer_question(df, question, history=None, mode="sales", out_dir=None):
    """Simple sequential pipeline used for quick testing. The app uses the LangGraph graph in graph.py."""
    ok, message = check_input(question)
    if not ok:
        return {"answer": message, "charts": [], "agents": []}

    llm = get_llm()
    route = route_question(question, df, history, llm, mode)
    if route["off_topic"]:
        return {"answer": OFF_TOPIC_MESSAGE, "charts": [], "agents": []}

    outputs, charts = [], []
    for name in route["agents"]:
        result = run_subagent(name, df, question, history, llm, mode, out_dir)
        outputs.append({"agent": name, "text": result["text"]})
        charts.extend(result["charts"])

    return {
        "answer": combine_answers(question, outputs, llm),
        "charts": list(dict.fromkeys(charts)),
        "agents": route["agents"],
    }


# ---------------------------------------------------------------
# 7. SELF TEST: run `python agents.py` (sales.csv) or `python agents.py tips.csv`
# ---------------------------------------------------------------
if __name__ == "__main__":
    import sys

    import pandas as pd

    path = sys.argv[1] if len(sys.argv) > 1 else "sales.csv"
    data_mode, data = G.build_dataset(pd.read_csv(path))
    print(f"File: {path} | mode: {data_mode} | rows: {len(data)}")

    if data_mode == "sales":
        test_questions = [
            "What are my top 3 products by revenue?",
            "And what about by profit?",
            "Show a pie chart of revenue by product",
            "What is my total profit and what is the forecast for the next 7 days?",
            "Who is the president of France?",
        ]
    else:
        test_questions = [q for _, q in G.suggest_questions(data)] + [
            "Show a box plot of the main numeric column by the first category",
            "What is the average salary by city?",
            "Who is the president of France?",
        ]

    chat_history = []
    for q in test_questions:
        print("\n" + "=" * 70)
        print("QUESTION:", q)
        out = answer_question(data, q, chat_history, data_mode)
        print("AGENTS USED:", out["agents"])
        print("CHARTS:", out["charts"])
        print("ANSWER:", out["answer"])
        chat_history += [HumanMessage(content=q), AIMessage(content=out["answer"])]
        time.sleep(3)  # small gap to stay inside the free Groq rate limit