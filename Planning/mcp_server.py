"""Read-only MCP tools shared by the planning demo and external MCP clients."""
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

import analysis

mcp = FastMCP("Nablus planning")
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


@mcp.tool(annotations=READ_ONLY)
def list_layers() -> dict[str, Any]:
    """List available sources, coverage, dates, fields, and supported operations."""
    return {"layers": analysis.catalogue()}


@mcp.tool(annotations=READ_ONLY)
def select_study_area(locality: str = "نابلس", bbox: list[float] | None = None) -> dict[str, Any]:
    """Select Nablus locality or clip it to [west, south, east, north] in WGS84."""
    area = analysis.study_area(locality, bbox)
    return {"feature": analysis.feature(area, layer="boundary"), "source": analysis.BOUNDARY_URL,
            "boundary_code": analysis.NABLUS_BOUNDARY, "pcbs_code": analysis.NABLUS_PCBS}


@mcp.tool(annotations=READ_ONLY)
def lookup_land_use(lon: float, lat: float) -> dict[str, Any]:
    """Return every planned designation intersecting a WGS84 point."""
    return analysis.land_use_at(lon, lat)


@mcp.tool(annotations=READ_ONLY)
def summarize_land_use(bbox: list[float] | None = None) -> dict[str, Any]:
    """Calculate areas, percentages and uncovered area for Nablus or a map selection."""
    return analysis.land_use_areas(bbox)


@mcp.tool(annotations=READ_ONLY)
def find_nearby_schools(lon: float, lat: float, distance_m: int = 500) -> dict[str, Any]:
    """Find OSM school geometries within a straight-line distance from a WGS84 point."""
    return analysis.nearby_schools(lon, lat, distance_m)


@mcp.tool(annotations=READ_ONLY)
def find_residential_school_gaps(distance_m: int = 500, bbox: list[float] | None = None) -> dict[str, Any]:
    """Subtract mapped school buffers from planned residential polygons."""
    return analysis.school_gap(distance_m, bbox)


@mcp.tool(annotations=READ_ONLY)
def get_population_projection(code: str = analysis.NABLUS_PCBS, year: int = 2026) -> dict[str, Any]:
    """Return a PCBS mid-year population projection at its published locality level."""
    return analysis.population(code, year)


@mcp.tool(annotations=READ_ONLY)
def rank_projected_growth(start: int = 2020, end: int = 2026, order: str = "absolute") -> dict[str, Any]:
    """Rank published Nablus Governorate locality projections by number or percent."""
    return analysis.growth(start, end, order)


@mcp.tool(annotations=READ_ONLY)
def search_planning_documents(query: str, scope: str = "all") -> dict[str, Any]:
    """Find indexed planning passages with source and article references."""
    return analysis.documents(query, scope)


if __name__ == "__main__":
    mcp.run(transport="stdio")
