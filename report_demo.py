"""Build synthetic, masked report examples. No production evidence is used."""
from pathlib import Path
import json

from app import examples, review
from assurance import assess, Portfolio
from coverage_demo import demo_plan
from coverage_report import coverage_html, navigator_layer
from reporting import html_report, pdf_report, Options
from lifecycle import evaluate, Selection
from rulebook import DEMO, load_package
from rule_report import change_report
from trend_demo import demo_history
from trend_report import monthly_report
from trends import Review, evaluate as review_trends
from interview import interview_html
from engine import RELEASE


def main():
    out = Path(__file__).parent / "output" / "pdf"
    out.mkdir(parents=True,exist_ok=True)
    case = examples()["cases"]["15 Shared dependency"]
    report = review(case)
    coverage = assess(Portfolio.model_validate(demo_plan()))
    coverage["synthetic"] = True
    package = load_package(DEMO)
    result = evaluate(Selection(package=package))
    trends = review_trends(Review(history=demo_history(),zone="HKT"))
    for lang in ("en","zh-HK"):
        options = Options(language=lang,zone="HKT")
        layer = navigator_layer(coverage,lang)
        (out/f"MissedSignal-v{RELEASE}-layer-{lang}.json").write_text(
            json.dumps(layer,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        for name,doc in [("case",html_report(report,options,synthetic=True)),
                         ("coverage",coverage_html(coverage,options,synthetic=True)),
                         ("rules",change_report(package,result,options,synthetic=True)),
                         ("trends",monthly_report(trends,options)),
                         ("interview",interview_html(lang))]:
            path = out / f"MissedSignal-v{RELEASE}-{name}-{lang}"
            path.with_suffix(".html").write_text(doc,encoding="utf8")
            path.with_suffix(".pdf").write_bytes(pdf_report(doc))
            print(path.name, "ready")


if __name__ == "__main__":
    main()
