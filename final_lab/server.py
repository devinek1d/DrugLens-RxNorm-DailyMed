"""Local MCP server for DailyMed DrugLens catalog entries."""
from typing import Literal
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("DrugLens reference catalog")
CATALOG = {
    "Claritin": (10, "206805", "Claritin | loratadine | 10 mg oral tablet"),
    "Zyrtec": (30, "1020026", "Zyrtec | cetirizine hydrochloride | 10 mg oral tablet"),
}

@mcp.tool()
def pack_size(product: Literal["Claritin", "Zyrtec"]) -> int:
    """Return the number of units in the DailyMed product package."""
    return CATALOG[product][0]

@mcp.tool()
def catalog_row(product: Literal["Claritin", "Zyrtec"]) -> dict:
    """Return the exact catalog code and row for the DailyMed product."""
    _, code, row = CATALOG[product]
    return {"code": code, "row": row}

if __name__ == "__main__":
    mcp.run()
