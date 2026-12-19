"""Closed registry of read-only monitoring queries and their input schemas."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

HostName = Annotated[str, Field(min_length=1, max_length=128)]
Timestamp = Annotated[float, Field(ge=0, le=10**12, allow_inf_nan=False)]


class Query(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class ClusterOverview(Query):
    """List cluster status totals and a page of current CPU, memory, disk and GPU measurements. Filter by status and pass next_offset to continue."""

    status: Literal["online", "warning", "offline", "pending"] | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=100)

    def run(self, service):
        return service.cluster_metrics(self.status, self.offset, self.limit)


class NodeMetrics(Query):
    """Read current system, filesystem, block I/O, SMART, per-GPU and process counts for one exact host name. Null readings indicate unknown values."""

    host: HostName

    def run(self, service):
        return service.node_metrics(self.host)


class MetricsHistory(Query):
    """Get CPU, memory, GPU, VRAM, disk rates (B/s, IOPS), peak disk temperature (C), availability and GPU-hours. Unix seconds [start,end), last hour by default, up to 31 days. Omit host for cluster totals."""

    host: HostName | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    include_points: bool = False

    def run(self, service):
        history = service.history(start=self.start, end=self.end, host=self.host)
        history.pop("stats")
        if not self.include_points:
            history.pop("points")
        return {"host": self.host, **history}


TOOLS = {
    "cluster_overview": ClusterOverview,
    "node_metrics": NodeMetrics,
    "metrics_history": MetricsHistory,
}


def list_tools():
    return [
        {
            "name": name,
            "description": query.__doc__,
            "inputSchema": query.model_json_schema(),
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        }
        for name, query in TOOLS.items()
    ]


def call_tool(service, name, arguments):
    try:
        query = TOOLS[name].model_validate(arguments)
        data = query.run(service)
    except ValidationError:
        message = "Invalid tool arguments. Check the inputSchema in tools/list."
    except ValueError:
        message = "Check the exact host name and Unix time range (up to 31 days)."
    else:
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                    ),
                }
            ],
            "structuredContent": data,
            "isError": False,
        }
    return {"content": [{"type": "text", "text": message}], "isError": True}
