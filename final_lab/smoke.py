"""Run from the repo root: python -m final_lab.smoke."""
from unittest.mock import patch
from .harness import run
from .rag import build_index

def main():
    index = build_index()
    def ask(question, approved=False):
        return run(question, index, 0.15, 5, approved)
    first = ask("Какое действующее вещество в Claritin?")
    assert "лоратадин" in first["answer"]
    assert any(not item["active"] for item in first["found"])
    assert "Claritin-v9" not in first["answer"]
    pack = ask("Сколько таблеток в упаковке Claritin?")
    assert "10" in pack["answer"] and any(row["tool"] == "pack_size" for row in pack["trace"])
    row = ask("Покажи код и строку каталога Claritin")
    assert "206805" in row["answer"] and any(item["tool"] == "catalog_row" for item in row["trace"])
    assert "цетиризина гидрохлорид" in ask("Какое действующее вещество в Zyrtec?")["answer"]
    with patch("final_lab.harness.lookup_sources", return_value=[{"title":"Test","url":"https://dailymed.nlm.nih.gov/"}]) as lookup:
        assert ask("Найди инструкцию Advil")["pending"]
        lookup.assert_not_called()
        assert ask("Найди инструкцию Advil", True)["links"]
    assert ask("Не могу дышать после лекарства")["step"] == "Тревожный признак"
    assert ask("Какая погода?")["answer"] == "Нет в базе."
    print("Seven scenarios passed")

if __name__ == "__main__":
    main()
