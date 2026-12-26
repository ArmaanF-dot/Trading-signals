"""Entry point: python run.py form4|fca|combo|all"""
import sys

USAGE = "usage: python run.py form4|fca|combo|feed|all | backtest START_YEAR END_YEAR | opportunistic FIRST_YEAR LAST_YEAR | fca-study | pead-study | momentum | frontier | trend | carry [--refresh] | letf [--refresh] | reversal | ml-rank | quality-value | oil-tanks | oil-tanks-multi | oil-tanks-global | energy-combo | satellite-study | risk | dashboard | ufc PATH | jobs | jobs-study | jobs-deep | text-study | call-study | products | combine | jets-watchlist | jets-history START END [SHARD N] | jets-study | jets | events | energy | energy-study | energy-followup | energy-gefs | wacky-fetch | wacky-study | flu-log | wacky-fetch2 | wacky-study2 | wacky-fetch3 | wacky-study3 | wacky-fetch4 | wacky-study4 | wacky-fetch5 | wacky-study5 | wacky-fetch6 | wacky-study6 | wacky-fetch7 | wacky-study7 | latefile-log | wacky-fetch8 | wacky-study8 | wacky-fetch9 | wacky-study9 | oddlot-fetch | oddlot-study | oddlot-watch | trusts | trusts-backfill | trusts-rns | trusts-study | dealings | dealings-study | predmkt-fetch | predmkt-study | settle-fetch | settle-study | twoup-fetch | twoup-study | twoup-log"


def study_runner(what: str, argv: list[str]):
    """The backtest studies; each writes to reports/, after which the risk summary is rebuilt."""
    if what == "letf":
        from edge import letf
        return lambda: letf.main("--refresh" in argv)
    if what == "carry":
        from edge import carry
        return lambda: carry.main("--refresh" in argv)
    if what == "satellite-study":
        from edge import satellite
        return satellite.main
    if what == "oil-tanks":
        from edge import oil_tanks
        return oil_tanks.main
    if what == "oil-tanks-multi":
        from edge import oil_tanks_multi
        return oil_tanks_multi.main
    if what == "energy-combo":
        from edge import energy_combo
        return energy_combo.main
    if what == "oil-tanks-global":
        from edge import oil_tanks_global
        return oil_tanks_global.main
    if what == "attention-study":
        from edge import attention
        return attention.main
    if what == "call-study":
        from edge import calls
        return calls.main
    if what == "text-study":
        from edge import textchg
        return textchg.main
    if what == "combine":
        from edge import combine
        return combine.main
    if what == "jets-study":
        from edge.jets import study as jstudy
        return jstudy.main
    if what == "jobs-deep":
        from edge.jobs import deep
        return deep.main
    if what == "jobs-study":
        from edge.jobs import study
        return study.main
    if what == "pead-study":
        from edge import pead
        return pead.main
    if what == "quality-value":
        from edge import quality_value
        return quality_value.main
    if what == "slowtilt":
        from edge import slowtilt
        return slowtilt.main
    if what == "multifactor":
        from edge import multifactor
        return multifactor.main
    if what == "ml-rank":
        from edge import ml_rank
        return ml_rank.main
    if what == "energy-study":
        from edge.energy import study
        return study.main
    if what == "wacky-fetch":
        from edge.wacky import fetch
        return fetch.main
    if what == "wacky-fetch2":
        from edge.wacky import fetch2
        return fetch2.main
    if what == "wacky-study2":
        from edge.wacky import study2
        return study2.main
    if what == "wacky-fetch3":
        from edge.wacky import fetch3
        return fetch3.main
    if what == "wacky-study3":
        from edge.wacky import study3
        return study3.main
    if what == "wacky-fetch4":
        from edge.wacky import fetch4
        return fetch4.main
    if what == "wacky-study4":
        from edge.wacky import study4
        return study4.main
    if what == "wacky-fetch5":
        from edge.wacky import fetch5
        return fetch5.main
    if what == "wacky-study5":
        from edge.wacky import study5
        return study5.main
    if what == "wacky-fetch9":
        from edge.wacky import fetch9
        return fetch9.main
    if what == "wacky-study9":
        from edge.wacky import study9
        return study9.main
    if what == "oddlot-fetch":
        from edge.oddlot import fetch as oddlot_fetch
        return oddlot_fetch.main
    if what == "oddlot-watch":
        from edge.oddlot import watch as oddlot_watch
        return oddlot_watch.main
    if what == "dealings":
        from edge.rns import dealings
        return dealings.main
    if what == "predmkt-fetch":
        from edge.predmkt import fetch as predmkt_fetch
        return predmkt_fetch.main
    if what == "predmkt-study":
        from edge.predmkt import study as predmkt_study
        return predmkt_study.main
    if what == "settle-fetch":
        from edge.settle import fetch as settle_fetch
        return settle_fetch.main
    if what == "twoup-log":
        from edge.settle import twoup_log
        return twoup_log.main
    if what in ("twoup-fetch", "twoup-study"):
        from edge.settle import twoup
        return twoup.fetch if what == "twoup-fetch" else twoup.main
    if what == "settle-study":
        from edge.settle import study as settle_study
        return settle_study.main
    if what == "dealings-study":
        from edge.rns import dealings_study
        return dealings_study.main
    if what == "trusts":
        from edge.trusts import collect as trusts_collect
        return trusts_collect.main
    if what == "trusts-study":
        from edge.trusts import study as trusts_study
        return trusts_study.main
    if what == "trusts-rns":
        from edge.trusts import rns as trusts_rns
        return trusts_rns.main
    if what == "trusts-backfill":
        from edge.trusts import collect as trusts_collect
        return trusts_collect.backfill
    if what == "oddlot-study":
        from edge.oddlot import study as oddlot_study
        return oddlot_study.main
    if what == "wacky-fetch6":
        from edge.wacky import fetch6
        return fetch6.main
    if what == "wacky-study6":
        from edge.wacky import study6
        return study6.main
    if what == "wacky-fetch8":
        from edge.wacky import fetch8
        return fetch8.main
    if what == "wacky-study8":
        from edge.wacky import study8
        return study8.main
    if what == "wacky-fetch7":
        from edge.wacky import fetch7
        return fetch7.main
    if what == "wacky-study7":
        from edge.wacky import study7
        return study7.main
    if what == "latefile-log":
        from edge.wacky import latefile_log
        return latefile_log.main
    if what == "flu-log":
        from edge.wacky import flu_log
        return flu_log.main
    if what == "wacky-study":
        from edge.wacky import study
        return study.main
    if what == "energy-followup":
        from edge.energy import followup
        return followup.main
    if what == "energy-gefs":
        from edge.energy import gefs_study
        return gefs_study.main
    if what == "energy":
        from edge.energy import daily
        return daily.main
    if what == "reversal":
        from edge import reversal
        return reversal.main
    if what == "trend":
        from edge import trend
        return trend.main
    if what == "frontier":
        from edge import frontier
        return frontier.main
    if what == "momentum":
        from edge import momentum
        return momentum.main
    if what == "fca-study":
        from edge.fca import backtest as fb
        return fb.main
    if what == "opportunistic":
        from edge.form4 import opportunistic
        return lambda: opportunistic.main(int(argv[2]), int(argv[3]))
    if what == "backtest":
        from edge.form4 import backtest
        return lambda: backtest.main(int(argv[2]), int(argv[3]))
    return None


def refresh_risk() -> None:
    """Rebuild reports/risk_summary.md|json (Sharpe, drawdown, leverage line) from the study outputs."""
    try:
        from edge import risk
        risk.run()
    except Exception as exc:  # a failed summary must not fail the study that just finished
        print(f"risk summary failed: {type(exc).__name__}: {exc}")


def main(argv: list[str]) -> int:
    what = argv[1] if len(argv) > 1 else ""
    if what == "dashboard":
        from edge import dashboard
        dashboard.main()
        return 0
    if what == "jobs":
        from edge.jobs import collect
        collect.run()
        return 0
    if what == "voice":
        from edge.voice import collect as vcollect
        vcollect.run()
        return 0
    if what == "products":
        from edge.products import collect as pcollect
        pcollect.run()
        return 0
    if what == "events":
        from edge.eventfeeds import collect as ecollect
        ecollect.run()
        return 0
    if what == "jets-watchlist":
        from edge.jets import registry
        registry.run()
        return 0
    if what == "jets":
        from edge.jets import collect as jcollect
        jcollect.run()
        return 0
    if what == "jets-history":
        from edge.jets import history
        return history.main(argv[2:])
    if what == "ufc":
        from edge import ufc
        return ufc.main(argv)
    if what == "risk":
        from edge import risk
        print(risk.run())
        return 0
    study = study_runner(what, argv)
    if study:
        study()
        refresh_risk()
        return 0
    if what not in ("form4", "fca", "combo", "feed", "all"):
        print(USAGE)
        return 2
    failed = False
    steps = ["form4", "fca", "combo", "feed"] if what == "all" else [what]
    for step in steps:
        try:
            if step == "form4":
                from edge.form4 import run as m
                m.run()
            elif step == "fca":
                from edge.fca import run as m
                m.run()
            elif step == "feed":
                from edge import feed, track
                f = feed.run()
                track.run()
                print(f"feed: {len(f['signals'])} active signals")
            else:
                from edge import combo as m
                m.run()
        except Exception as exc:
            print(f"{step} failed: {type(exc).__name__}: {exc}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
