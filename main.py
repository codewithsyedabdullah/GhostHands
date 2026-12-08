"""GhostHands entry point.

    python main.py                      # open the desktop UI
    python main.py --demo-notepad       # run the Notepad demo from the terminal
    python main.py --run "Open Notepad and write 'hi'"   # plan + run any instruction
    python main.py --autonomous "open chrome and search AI research papers"   # autonomous ReAct loop
"""

from __future__ import annotations

import argparse

from config import ensure_runtime_dirs


def _cli_confirm(plan) -> bool:
    print(f"\nPlan: {plan.goal}")
    for action in plan.actions:
        flag = "  [HIGH RISK]" if action.risk_level == "high" or action.requires_confirmation else ""
        print(f"  {action.id}: {action.type} target={action.target} params={action.params}{flag}")
    answer = input("\nExecute this plan on your desktop? [y/N] ").strip().lower()
    return answer in ("y", "yes")


def main() -> None:
    parser = argparse.ArgumentParser(description="GhostHands")
    parser.add_argument("--demo-notepad", action="store_true", help="Run the Notepad demo")
    parser.add_argument("--text", default="Hello from GhostHands", help="Text for Notepad demo")
    parser.add_argument("--run", metavar="INSTRUCTION", help="Plan and run a natural-language instruction")
    parser.add_argument("--autonomous", metavar="INSTRUCTION", help="Run the autonomous Observe->Think->Act loop")
    parser.add_argument("--provider", default=None, help="LLM provider: mock (default) or openai")
    args = parser.parse_args()

    ensure_runtime_dirs()

    if args.demo_notepad or args.run:
        from agent.orchestrator import GhostHandsOrchestrator

        orch = GhostHandsOrchestrator(provider_name=args.provider)
        if args.run:
            result = orch.run_instruction(args.run, on_step=print, confirm=_cli_confirm)
        elif args.autonomous:
            def _confirm(action) -> bool:
                flag = "  [HIGH RISK]" if action.risk_level == "high" or action.requires_confirmation else ""
                print(f"\n[Autonomous] {action.type} target={action.target} params={action.params}{flag}")
                answer = input("Approve this desktop action? [y/N] ").strip().lower()
                return answer in ("y", "yes")

            result = orch.run_autonomous(args.autonomous, on_step=print, confirm=_confirm)
            print(result.message)
            print(f"Steps: {result.steps}  Done: {result.done}  Reply: {result.reply}")
            if result.trace:
                print("Trace:")
                for t in result.trace:
                    print(f"  step {t['step']}: {t['action']['type']} -> {'ok' if t['ok'] else 'failed'} ({t['message']})")
            raise SystemExit(0 if result.ok else 1)
        else:
            result = orch.run_notepad_demo(text=args.text, on_step=print)
        print(result.message)
        if result.output_path:
            print(f"Output: {result.output_path}")
        raise SystemExit(0 if result.ok else 1)

    from interface.launcher import run_app

    run_app()


if __name__ == "__main__":
    main()
