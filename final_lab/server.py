"""Local MCP server for synthetic DrugLens catalog entries."""
from typing import Literal
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("DrugLens reference catalog")
CATALOG = {
    "DemoA": (10, "DEMO-TAB", "DemoA | Альфамин | таблетка"),
    "DemoB": (20, "DEMO-CAP", "DemoB | Бетамин | капсула"),
}

@mcp.tool()
def pack_size(product: Literal["DemoA", "DemoB"]) -> int:
    """Return the number of units in the synthetic product package."""
    return CATALOG[product][0]

@mcp.tool()
def catalog_row(product: Literal["DemoA", "DemoB"]) -> dict:
    """Return the exact catalog code and row for the synthetic product."""
    _, code, row = CATALOG[product]
    return {"code": code, "row": row}

if __name__ == "__main__":
    mcp.run()
