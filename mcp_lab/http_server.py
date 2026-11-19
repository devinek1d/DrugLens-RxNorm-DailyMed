"""Run with: python -m mcp_lab.http_server (127.0.0.1:8000/mcp)."""
from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from . import calculators as calc

mcp = MCPServer("DrugLens network calculators", version="1.0.0")


@mcp.tool(title="Индекс массы тела")
def network_bmi(weight_kg: Annotated[float, Field(gt=0, le=500, description="Масса, кг")],
                height_cm: Annotated[float, Field(ge=50, le=250, description="Рост, см")]) -> dict:
    """Оценить индекс массы тела взрослого."""
    return calc.bmi(weight_kg, height_cm)


@mcp.tool(title="Шкала комы Глазго")
def network_gcs(eye: Annotated[int, Field(ge=1, le=4)],
                verbal: Annotated[int, Field(ge=1, le=5)],
                motor: Annotated[int, Field(ge=1, le=6)]) -> dict:
    """Сумма E + V + M для оценки уровня сознания."""
    return calc.gcs(eye, verbal, motor)


@mcp.tool(title="Клиренс креатинина")
def network_crcl(age_years: Annotated[int, Field(ge=18, le=120)],
                 weight_kg: Annotated[float, Field(gt=0, le=500)],
                 creatinine_mg_dl: Annotated[float, Field(gt=0, le=30)],
                 female: bool = False) -> dict:
    """Оценка клиренса по Cockcroft–Gault."""
    return calc.crcl(age_years, weight_kg, creatinine_mg_dl, female)


@mcp.tool(title="CHA₂DS₂-VASc")
def network_chads_vasc(age_years: Annotated[int, Field(ge=18, le=120)],
                       chf: bool = False, hypertension: bool = False,
                       diabetes: bool = False, stroke_tia: bool = False,
                       vascular_disease: bool = False, female: bool = False) -> dict:
    """Сложить факторы риска инсульта при фибрилляции предсердий."""
    return calc.chads_vasc(chf, hypertension, age_years, diabetes, stroke_tia, vascular_disease, female)


@mcp.tool(title="Кальций с поправкой на альбумин")
def network_corrected_calcium(calcium_mg_dl: Annotated[float, Field(gt=0, le=30, description="Общий кальций, мг/дл")],
                              albumin_g_dl: Annotated[float, Field(gt=0, le=8, description="Альбумин, г/дл")]) -> dict:
    """Приблизительная поправка общего кальция на альбумин."""
    return calc.corrected_calcium(calcium_mg_dl, albumin_g_dl)


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8000,
            streamable_http_path="/mcp", json_response=True, stateless_http=True)
