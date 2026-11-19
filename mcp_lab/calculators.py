"""Deterministic, educational clinical calculators served through MCP."""
from __future__ import annotations

from typing import Any


def bmi(weight_kg: float, height_cm: float) -> dict[str, Any]:
    value = weight_kg / (height_cm / 100) ** 2
    status = "Ниже нормы" if value < 18.5 else "Норма" if value < 25 else "Выше нормы" if value < 30 else "Ожирение"
    return {
        "value": round(value, 1), "unit": "кг/м²", "status": status,
        "components": {"масса_кг": weight_kg, "рост_см": height_cm},
        "explanation": "ИМТ = масса (кг) / рост (м)². Категории применяются к взрослым.",
        "source": "https://www.who.int/data/gho/data/themes/topics/topic-details/GHO/body-mass-index",
    }


def gcs(eye: int, verbal: int, motor: int) -> dict[str, Any]:
    total = eye + verbal + motor
    status = "Тяжёлое нарушение" if total <= 8 else "Умеренное нарушение" if total <= 12 else "Лёгкое нарушение" if total < 15 else "15 баллов"
    return {
        "value": total, "unit": "баллов", "status": status,
        "components": {"открывание_глаз": eye, "речевая_реакция": verbal, "двигательная_реакция": motor},
        "explanation": "Шкала Глазго: E + V + M. Результат зависит от корректной клинической оценки каждой реакции.",
        "source": "https://www.glasgowcomascale.org/",
    }


def crcl(age_years: int, weight_kg: float, creatinine_mg_dl: float, female: bool) -> dict[str, Any]:
    base = (140 - age_years) * weight_kg / (72 * creatinine_mg_dl)
    value = base * (0.85 if female else 1.0)
    return {
        "value": round(value, 1), "unit": "мл/мин", "status": "Расчётная оценка",
        "components": {"возраст": age_years, "масса_кг": weight_kg, "креатинин_мг_дл": creatinine_mg_dl, "женский_пол": female},
        "explanation": "Клиренс креатинина по Cockcroft–Gault; это оценка, а не измеренное значение. Для лекарственного дозирования необходима клиническая проверка.",
        "source": "https://pubmed.ncbi.nlm.nih.gov/1244564/",
    }


def chads_vasc(chf: bool, hypertension: bool, age_years: int, diabetes: bool,
               stroke_tia: bool, vascular_disease: bool, female: bool) -> dict[str, Any]:
    parts = {
        "сердечная_недостаточность": int(chf), "гипертензия": int(hypertension),
        "возраст": 2 if age_years >= 75 else 1 if age_years >= 65 else 0,
        "диабет": int(diabetes), "инсульт_или_ТИА": 2 * int(stroke_tia),
        "сосудистое_заболевание": int(vascular_disease), "женский_пол": int(female),
    }
    return {
        "value": sum(parts.values()), "unit": "баллов", "status": "Требует клинической интерпретации",
        "components": parts,
        "explanation": "CHA₂DS₂-VASc используется для оценки факторов риска инсульта при фибрилляции предсердий. Балл сам по себе не определяет лечение.",
        "source": "https://pubmed.ncbi.nlm.nih.gov/19762550/",
    }


def corrected_calcium(calcium_mg_dl: float, albumin_g_dl: float) -> dict[str, Any]:
    value = calcium_mg_dl + 0.8 * (4 - albumin_g_dl)
    return {
        "value": round(value, 2), "unit": "мг/дл", "status": "Расчётная оценка",
        "components": {"кальций_мг_дл": calcium_mg_dl, "альбумин_г_дл": albumin_g_dl},
        "explanation": "Поправка общего кальция на альбумин приблизительна; при сомнении измеряют ионизированный кальций.",
        "source": "https://pubmed.ncbi.nlm.nih.gov/5014687/",
    }
