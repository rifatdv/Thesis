import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solarintel.explain import Decision, check_numbers, explain, extract_numbers  # noqa: E402

D = Decision("2021-03-02", "Boro", 36, 104.6, 10.5, -14.2, -23.2, 3.4, 98.0, False, ("PLANNED_DEFICIT",))


def test_template_has_no_unsupported_numbers():
    for lang in ("en", "bn"):
        out = explain(D, lang)
        assert check_numbers(out["text"], out["allowed"]) == []


def test_bangla_digits_are_checked():
    assert extract_numbers("প্রায় ১০৫ ঘনমিটার") == ["105"]
    out = explain(D, "bn")
    assert check_numbers(out["text"] + " ৯৯৯ ঘনমিটার", out["allowed"]) == ["999"]


def test_injected_number_flagged():
    out = explain(D, "en")
    assert check_numbers(out["text"].replace("105 m3", "150 m3"), out["allowed"]) == ["150"]
