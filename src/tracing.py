"""
Tracing (Part E) - OpenTelemetry -> Azure Application Insights.

setup_tracing() once at start-up, then use `tracer` to create spans:

    with tracer.start_as_current_span("triage_agent") as span:
        span.set_attribute("triage.risk", "High")

What ends up in one trace (one complaint):
    case                        <- our span, root of the trace
    ├── triage_agent            <- our span (+ Foundry agent call, auto)
    ├── resolution_agent        <- our span (+ Foundry agent calls, auto)
    │   ├── search_regulations  <- our span (+ Azure AI Search HTTP call, auto)
    │   └── deadline_tool (MCP) <- our span (the MCP call runs inside Foundry)
    └── approval_request        <- our span (+ Logic App HTTP call, auto)

The same Application Insights resource also receives the Function App's logs
(MCP tool, approval page), so the whole flow is in one place.
The complaint narratives are already masked by the CFPB (XX/XX, XXXX).
"""

import os

from dotenv import load_dotenv
from opentelemetry import trace

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(ROOT, ".env"))

tracer = trace.get_tracer("complaint-copilot")
_ready = False


def setup_tracing():
    global _ready
    if _ready:
        return
    conn = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if not conn:
        print("Tracing off: APPLICATIONINSIGHTS_CONNECTION_STRING not set")
        return

    # name shown for our app in Application Insights (instead of "unknown_service")
    os.environ.setdefault("OTEL_SERVICE_NAME", "complaint-copilot")

    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor(connection_string=conn)

    # Foundry agent calls (preview feature, needs this flag)
    os.environ["AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING"] = "true"
    from azure.ai.projects.telemetry import AIProjectInstrumentor
    AIProjectInstrumentor().instrument(enable_content_recording=True)
    _ready = True


def current_trace_id():
    """32-character trace id of the current span (to put in the audit log)."""
    ctx = trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return ""
    return format(ctx.trace_id, "032x")


def flush():
    """Send any buffered spans before the program exits."""
    provider = trace.get_tracer_provider()
    if hasattr(provider, "force_flush"):
        provider.force_flush()
