"""`liveops` command line: serve, ask, draft, eval, openapi."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

OPENAPI_PATH = Path("docs/openapi.json")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="liveops")
    sub = p.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve", help="run the HTTP API")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    a = sub.add_parser("ask", help="ask a support question in-process")
    a.add_argument("question")
    a.add_argument("--lang")
    a.add_argument("--player-id")
    a.add_argument("--as-of", type=date.fromisoformat)
    d = sub.add_parser("draft", help="draft patch notes from a ticket CSV")
    d.add_argument("csv")
    e = sub.add_parser("eval", help="run the evaluation set")
    e.add_argument("--gate", action="store_true", help="exit 1 if a threshold is missed")
    o = sub.add_parser("openapi", help="write docs/openapi.json")
    o.add_argument("--check", action="store_true", help="exit 1 if the committed spec drifted")
    args = p.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        from liveops.api import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
        return 0
    if args.cmd == "ask":
        from dataclasses import asdict

        from liveops import rules, support
        from liveops.api import create_app
        from liveops.config import Settings
        from liveops.llm import StubLLM

        s = Settings()
        engine = create_app(s).state.engine
        ans = support.ask(
            engine,
            StubLLM(),
            rules.load_rules(s.escalation_config),
            args.question,
            as_of=args.as_of or s.current_date(),
            lang=args.lang,
            player_id=args.player_id,
        )
        print(json.dumps(asdict(ans), indent=2, ensure_ascii=False, default=str))
        return 0
    if args.cmd == "draft":
        from liveops import patchnotes
        from liveops.llm import StubLLM

        print(patchnotes.to_markdown(patchnotes.draft(StubLLM(), patchnotes.load_csv(args.csv))))
        return 0
    if args.cmd == "eval":
        from liveops.evals import run

        return run(gate=args.gate)
    if args.cmd == "openapi":
        from liveops.api import create_app

        spec = json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"
        if args.check:
            ok = OPENAPI_PATH.exists() and OPENAPI_PATH.read_text() == spec
            print(
                "openapi spec up to date" if ok else "openapi spec drifted: run `liveops openapi`"
            )
            return 0 if ok else 1
        OPENAPI_PATH.write_text(spec)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
