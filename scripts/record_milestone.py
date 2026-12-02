from pathlib import Path
import argparse
import json
import re
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
MILESTONES = ROOT / "docs" / "milestones"
LINKEDIN = ROOT / "docs" / "linkedin"
README = ROOT / "README.md"

START = "<!-- LY RAX MILESTONES START -->"
END = "<!-- LY RAX MILESTONES END -->"


def load_reports():
    candidates = []

    for path in REPORTS.glob("*.json"):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        if report.get("status") != "PASS":
            continue

        capabilities = report.get("capabilities", {})
        verified = [
            value for key, value in capabilities.items()
            if key != "test_case_loading"
            and isinstance(value, dict)
            and value.get("status") == "PASS"
            and value.get("passed", 0) > 0
        ]

        if not verified:
            continue

        report["_source_file"] = path
        report["_verified_capabilities"] = verified
        candidates.append(report)

    return candidates


def select_report(evaluation_id=None):
    reports = load_reports()

    if evaluation_id:
        reports = [
            report for report in reports
            if report.get("evaluation_id") == evaluation_id
        ]

    if not reports:
        raise RuntimeError(
            "No successful evaluation with at least one passing "
            "capability was found."
        )

    return max(
        reports,
        key=lambda report: report.get("evaluated_at", "")
    )


def safe_filename(value):
    return re.sub(r"[^a-zA-Z0-9._-]", "-", value)


def format_milestone(report):
    agent = report.get("agent", {})
    evaluation_id = report["evaluation_id"]
    evaluated_at = report.get("evaluated_at", "")
    date = evaluated_at[:10] or datetime.now(timezone.utc).date().isoformat()

    capabilities = report["_verified_capabilities"]
    protocols = report.get("protocols", {})
    protocol_names = ", ".join(protocols.keys()) or "Not specified"

    lines = [
        f"# Lyrax Engineering Milestone: {agent.get('name', 'Agent Verification')}",
        "",
        f"**Date:** {date}",
        "**Milestone:** Successful external-agent verification",
        "",
        "## Summary",
        "",
        f"Lyrax successfully evaluated **{agent.get('name', 'an external agent')}** "
        f"using {protocol_names}. The evaluation included protocol validation, "
        "task execution, capability scoring, and persistent evidence generation.",
        "",
        "## Agent",
        "",
        f"- **Name:** {agent.get('name', 'Unknown')}",
        f"- **Provider:** {agent.get('provider', 'Unknown')}",
        f"- **Version:** {agent.get('version', 'Unknown')}",
        f"- **Claimed capabilities:** {', '.join(agent.get('claimed_capabilities', []))}",
        "",
        "## Verified Capabilities",
        "",
        "| Capability | Status | Tests passed | Accuracy |",
        "|---|---:|---:|---:|",
    ]

    for capability in capabilities:
        lines.append(
            f"| {capability.get('test_cases', [{}])[0].get('capability', 'Unknown')} "
            f"| {capability.get('status')} "
            f"| {capability.get('passed', 0)}/{capability.get('total', 0)} "
            f"| {capability.get('accuracy', 'N/A')}% |"
        )

    lines.extend([
        "",
        "## Protocol Verification",
        "",
        "| Protocol | Status |",
        "|---|---|",
    ])

    for name, result in protocols.items():
        lines.append(f"| {name} | {result.get('status', 'Unknown')} |")

    lines.extend([
        "",
        "## Evidence",
        "",
        f"- **Evaluation ID:** `{evaluation_id}`",
        f"- **Evidence SHA-256:** `{report.get('evidence_hash', 'Not recorded')}`",
        f"- **JSON report:** `../../reports/{report['_source_file'].name}`",
    ])

    markdown_report = REPORTS / f"{evaluation_id}.md"
    if markdown_report.exists():
        lines.append(
            f"- **Human-readable report:** `../../reports/{markdown_report.name}`"
        )

    lines.extend([
        "",
        "## Performance",
        "",
    ])

    for capability in capabilities:
        performance = capability.get("performance")
        if performance:
            lines.extend([
                f"- Total calls: {performance.get('total_calls', 'N/A')}",
                f"- Successful calls: {performance.get('successful_calls', 'N/A')}",
                f"- Failed calls: {performance.get('failed_calls', 'N/A')}",
                f"- Median latency: {performance.get('median_latency_ms', 'N/A')} ms",
                f"- Wrong-answer rate: {performance.get('wrong_answer_rate', 'N/A')}",
            ])

    lines.extend([
        "",
        "## Scope and Limitations",
        "",
        "This report documents the specific agent and test cases evaluated. "
        "Passing results do not establish reliability across all agents, "
        "complex reasoning tasks, or production environments.",
        "",
        "Evidence hashes provide integrity checking against the stored report; "
        "they do not independently establish the identity of its creator.",
        "",
        "---",
        "",
        "*Generated automatically by the Lyrax Milestone Recorder.*",
        "",
    ])

    return date, "\n".join(lines)


def update_readme(date, milestone_path):
    content = README.read_text(encoding="utf-8")

    section = (
        f"{START}\n"
        "## Latest Verified Milestone\n\n"
        f"**{date}** ? Successfully evaluated an external AI agent "
        "through Lyrax's verification pipeline.\n\n"
        f"[Read the engineering milestone]({milestone_path.as_posix()}).\n"
        f"{END}"
    )

    if START in content and END in content:
        before = content.split(START)[0].rstrip()
        after = content.split(END, 1)[1].lstrip()
        updated = before + "\n\n" + section + "\n"
        if after:
            updated += "\n" + after
    else:
        updated = content.rstrip() + "\n\n" + section + "\n"

    README.write_text(updated, encoding="utf-8")


def create_linkedin_draft(report):
    agent = report.get("agent", {})
    capabilities = report["_verified_capabilities"]
    evaluation_id = report["evaluation_id"]
    date = report.get("evaluated_at", "")[:10]

    passed = sum(item.get("passed", 0) for item in capabilities)
    total = sum(item.get("total", 0) for item in capabilities)

    text = f"""A new engineering milestone for Lyrax.

Lyrax successfully evaluated an independently developed AI agent: {agent.get('name', 'External agent')}.

The evaluation demonstrated:
- Agent discovery and protocol validation.
- Actual task execution.
- Capability evaluation against test cases.
- Persistent verification evidence.
- Evidence integrity verification.

Results: {passed}/{total} capability tests passed.

This is a specific interoperability result, not a claim of universal agent reliability. The next step is expanding verification across more agents and capabilities.

Building toward a world where AI agents are discoverable, testable, and independently verifiable.

Lyrax ? Discover. Verify. Orchestrate.

Evaluation reference: {evaluation_id}
Date: {date}
"""

    return text


def main():
    parser = argparse.ArgumentParser(
        description="Generate Lyrax engineering milestone documentation."
    )
    parser.add_argument(
        "--evaluation-id",
        help="Use a specific successful evaluation instead of the latest."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the selected evaluation without writing files."
    )
    args = parser.parse_args()

    report = select_report(args.evaluation_id)
    date, document = format_milestone(report)

    evaluation_id = safe_filename(report["evaluation_id"])
    milestone_name = f"{date}-{evaluation_id}.md"
    milestone_path = MILESTONES / milestone_name
    linkedin_path = LINKEDIN / f"{date}-{evaluation_id}.md"

    print("\nLYRAX MILESTONE RECORDER")
    print("-----------------------")
    print("Selected evaluation:", report["evaluation_id"])
    print("Agent:", report.get("agent", {}).get("name"))
    print("Verified capabilities:", len(report["_verified_capabilities"]))

    if args.dry_run:
        print("\nDRY RUN: No files were changed.")
        return

    MILESTONES.mkdir(parents=True, exist_ok=True)
    LINKEDIN.mkdir(parents=True, exist_ok=True)

    milestone_path.write_text(document, encoding="utf-8")
    linkedin_path.write_text(
        create_linkedin_draft(report),
        encoding="utf-8"
    )

    update_readme(
        date,
        Path("docs") / "milestones" / milestone_name
    )

    print("\nGenerated:")
    print("-", milestone_path.relative_to(ROOT))
    print("-", linkedin_path.relative_to(ROOT))
    print("- README.md updated")
    print("- Original evaluation evidence preserved")
    print("\nNo Git commit, push, or social post was performed.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, OSError) as exc:
        print(f"Milestone Recorder failed: {exc}", file=sys.stderr)
        sys.exit(1)
