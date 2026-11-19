"""Run with: python -m mcp_lab.stdio_server"""
from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from . import calculators as calc

mcp = MCPServer("DrugLens calculators", version="1.0.0")


@mcp.tool(title="Индекс массы тела")
def calculate_bmi(weight_kg: Annotated[float, Field(gt=0, le=500, description="Масса, кг")],
                  height_cm: Annotated[float, Field(ge=50, le=250, description="Рост, см")]) -> dict:
    """Рассчитать ИМТ взрослого человека."""
    return calc.bmi(weight_kg, height_cm)


@mcp.tool(title="Шкала комы Глазго")
def calculate_gcs(eye: Annotated[int, Field(ge=1, le=4, description="Открывание глаз: 1–4")],
                  verbal: Annotated[int, Field(ge=1, le=5, description="Речевая реакция: 1–5")],
                  motor: Annotated[int, Field(ge=1, le=6, description="Двигательная реакция: 1–6")]) -> dict:
    """Сложить три компонента шкалы Глазго."""
    return calc.gcs(eye, verbal, motor)


@mcp.tool(title="Клиренс креатинина Cockcroft–Gault")
def calculate_crcl(age_years: Annotated[int, Field(ge=18, le=120, description="Возраст, годы")],
                   weight_kg: Annotated[float, Field(gt=0, le=500, description="Масса, кг")],
                   creatinine_mg_dl: Annotated[float, Field(gt=0, le=30, description="Креатинин, мг/дл")],
                   female: bool = False) -> dict:
    """Оценить клиренс креатинина по Cockcroft–Gault."""
    return calc.crcl(age_years, weight_kg, creatinine_mg_dl, female)


@mcp.tool(title="Каталог калькуляторов")
def list_calculators() -> dict:
    """Показать методики, границы входных параметров, единицы измерения и источники."""
    return {"calculators": [
        {"name": "calculate_bmi", "method": "масса / рост²", "bounds": {"weight_kg": "(0, 500]", "height_cm": "[50, 250]"}, "unit": "кг/м²", "source": calc.bmi(70, 170)["source"]},
        {"name": "calculate_gcs", "method": "E + V + M", "bounds": {"eye": "[1, 4]", "verbal": "[1, 5]", "motor": "[1, 6]"}, "unit": "баллы", "source": calc.gcs(4, 5, 6)["source"]},
        {"name": "calculate_crcl", "method": "Cockcroft–Gault", "bounds": {"age_years": "[18, 120]", "weight_kg": "(0, 500]", "creatinine_mg_dl": "(0, 30]"}, "unit": "мл/мин", "source": calc.crcl(40, 70, 1, False)["source"]},
    ]}


if __name__ == "__main__":
    mcp.run(transport="stdio")
