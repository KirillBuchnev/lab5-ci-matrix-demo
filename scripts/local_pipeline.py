#!/usr/bin/env python3
"""Локальный прогон пайплайна из .github/workflows/ci.yml.

Запускает те же стадии (lint → build-test → security → package → deploy-staging)
теми же командами, что и GitHub Actions, но на локальной машине.
Нужен Docker для стадий package/deploy-staging.

Примеры:
    python scripts/local_pipeline.py                 # события push в main
    python scripts/local_pipeline.py --event pull_request
    python scripts/local_pipeline.py --no-deploy     # без подъёма стенда
    python scripts/local_pipeline.py --only lint build-test
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ["user_service", "order_service", "gateway"]
PORTS = {"user_service": 8081, "order_service": 8082, "gateway": 8080}

GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
RESET = "\033[0m"


def color(text: str, code: str) -> str:
    if os.environ.get("NO_COLOR"):
        return text
    return f"{code}{text}{RESET}"


@dataclass
class Step:
    name: str
    code: int
    output: str
    skipped: bool = False


@dataclass
class Job:
    name: str
    steps: list[Step] = field(default_factory=list)
    seconds: float = 0.0
    skipped_reason: str | None = None

    @property
    def status(self) -> str:
        if self.skipped_reason:
            return "skipped"
        if any(s.code != 0 for s in self.steps):
            return "failure"
        return "success"


def venv_bin(name: str) -> str:
    candidate = ROOT / ".venv" / "bin" / name
    if candidate.exists():
        return str(candidate)
    found = shutil.which(name)
    if not found:
        print(color(f"Не найдено: {name}. Выполните `make venv`.", RED))
        raise SystemExit(2)
    return found


def display(cmd: list[str]) -> str:
    parts = [Path(cmd[0]).name] + cmd[1:]
    line = " ".join(parts)
    return line.replace(str(ROOT) + "/", "")


def run_step(name: str, cmd: list[str], cwd: Path | None = None, quiet: bool = False) -> Step:
    printable = display(cmd)
    if not quiet:
        print(f"  {DIM}$ {printable}{RESET}")
    started = time.time()
    proc = subprocess.run(
        cmd, cwd=str(cwd or ROOT), text=True, capture_output=True, env={**os.environ, "PYTHONPATH": "."}
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    elapsed = time.time() - started
    if quiet:
        return Step(name=name, code=proc.returncode, output=output)
    mark = color("✓", GREEN) if proc.returncode == 0 else color("✗", RED)
    print(f"  {mark} {name} {DIM}{elapsed:.1f}s{RESET}")
    if proc.returncode != 0:
        print(indent(output.strip(), "    "))
    return Step(name=name, code=proc.returncode, output=output)


def indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def http_get(url: str, attempts: int = 30, delay: float = 1.0) -> tuple[int | None, str]:
    """GET с ретраями: контейнер поднимается несколько секунд."""
    last_error = ""
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                return response.status, response.read().decode()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = str(exc)
            if attempt < attempts:
                time.sleep(delay)
    return None, last_error


def header(text: str) -> None:
    print()
    print(color(f"▶ {text}", BOLD + CYAN))


def job_lint() -> Job:
    job = Job("lint")
    started = time.time()
    header("lint — ruff check + ruff format --check")
    ruff = venv_bin("ruff")
    job.steps.append(run_step("ruff check services", [ruff, "check", "services"]))
    if job.steps[-1].code == 0:
        job.steps.append(run_step("ruff format --check services", [ruff, "format", "--check", "services"]))
    job.seconds = time.time() - started
    return job


def job_build_test(service: str, quiet: bool = False) -> Job:
    job = Job(f"build-test ({service})")
    started = time.time()
    workdir = ROOT / "services" / service
    python = str(ROOT / ".venv" / "bin" / "python") if (ROOT / ".venv" / "bin" / "python").exists() else sys.executable
    pytest = venv_bin("pytest")

    job.steps.append(
        run_step(f"compileall {service}", [python, "-m", "compileall", "-q", "app"], cwd=workdir, quiet=quiet)
    )
    if job.steps[-1].code == 0:
        job.steps.append(run_step(f"pytest {service}", [pytest], cwd=workdir, quiet=quiet))
    job.seconds = time.time() - started
    return job


def pytest_summary(job: Job) -> str:
    for step in reversed(job.steps):
        for line in reversed(step.output.splitlines()):
            stripped = line.strip()
            if "passed" in stripped or "failed" in stripped or "error" in stripped:
                return stripped.strip("= ")
    return ""


def job_security() -> Job:
    job = Job("security")
    started = time.time()
    header("security — pip-audit по requirements.txt каждого сервиса")
    audit = venv_bin("pip-audit")
    for service in SERVICES:
        req = ROOT / "services" / service / "requirements.txt"
        step = run_step(f"pip-audit {service}", [audit, "-r", str(req)])
        job.steps.append(step)
        if step.code != 0:
            network_markers = ("ConnectionError", "Failed to fetch", "Max retries", "SSLError", "Temporary failure")
            if any(marker in step.output for marker in network_markers):
                step.skipped = True
                print(color("    нет доступа к базе уязвимостей — стадия пропущена локально", YELLOW))
    job.seconds = time.time() - started
    return job


def job_package(service: str, quiet: bool = False) -> Job:
    job = Job(f"package ({service})")
    started = time.time()
    tag = f"lab5/{service.replace('_', '-')}:local"
    job.steps.append(
        run_step(
            f"docker build {service}",
            ["docker", "build", "-q", "-t", tag, str(ROOT / "services" / service)],
            quiet=quiet,
        )
    )
    job.seconds = time.time() - started
    return job


def job_deploy(keep: bool) -> Job:
    job = Job("deploy-staging")
    started = time.time()
    header("deploy-staging — docker compose up + smoke /healthz")
    env = {**os.environ, "REGISTRY": "lab5", "TAG": "local"}

    print(f"  {DIM}$ docker compose up -d --build{RESET}")
    up = subprocess.run(
        ["docker", "compose", "up", "-d", "--build"],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        env=env,
    )
    job.steps.append(Step("docker compose up", up.returncode, (up.stdout or "") + (up.stderr or "")))
    if up.returncode != 0:
        print(indent(((up.stdout or "") + (up.stderr or "")).strip(), "    "))
        job.seconds = time.time() - started
        return job

    ok = True
    for service, port in PORTS.items():
        url = f"http://localhost:{port}/healthz"
        print(f"  {DIM}$ curl -fsS {url}{RESET}")
        started_check = time.time()
        status, body = http_get(url)
        compact = body.replace(" ", "").strip()
        passed = status == 200 and '"status":"ok"' in compact
        mark = color("✓", GREEN) if passed else color("✗", RED)
        print(f"  {mark} GET /healthz {service} {DIM}{time.time() - started_check:.1f}s{RESET}")
        if not passed:
            print(f"    {body.strip()[:300]}")
            ok = False
        job.steps.append(Step(f"GET /healthz {service}", 0 if passed else 1, body))

    if ok:
        print(f"  {DIM}$ curl -fsS http://localhost:8080/api/users{RESET}")
        status, body = http_get("http://localhost:8080/api/users", attempts=5)
        passed = status == 200 and '"count"' in body
        mark = color("✓", GREEN) if passed else color("✗", RED)
        print(f"  {mark} GET /api/users через gateway{RESET}")
        if passed:
            print(f"    {DIM}{body.strip()[:120]}{RESET}")
        job.steps.append(Step("GET /api/users", 0 if passed else 1, body))

    if not keep:
        print(f"  {DIM}$ docker compose down{RESET}")
        subprocess.run(["docker", "compose", "down"], cwd=str(ROOT), capture_output=True, text=True, env=env)

    job.seconds = time.time() - started
    return job


def summary(jobs: list[Job]) -> int:
    print()
    print(color("Итоги прогона", BOLD))
    width = max(len(j.name) for j in jobs) + 2
    failed = 0
    for job in jobs:
        if job.status == "success":
            mark = color("✓", GREEN)
        elif job.status == "skipped":
            mark = color("-", YELLOW)
        else:
            mark = color("✗", RED)
            failed += 1
        note = f"  {DIM}{job.skipped_reason}{RESET}" if job.skipped_reason else ""
        print(f"  {mark} {job.name:<{width}} {job.seconds:>6.1f}s{note}")
    print()
    if failed:
        print(color(f"Пайплайн упал: неуспешных job'ов — {failed}.", RED + BOLD))
    else:
        print(color("Пайплайн прошёл.", GREEN + BOLD))
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Локальный прогон CI/CD из ci.yml")
    parser.add_argument("--event", choices=["push", "pull_request", "workflow_dispatch"], default="push")
    parser.add_argument("--only", nargs="*", choices=["lint", "build-test", "security", "package", "deploy"], default=None)
    parser.add_argument("--no-deploy", action="store_true", help="не поднимать стенд")
    parser.add_argument("--keep", action="store_true", help="оставить стенд запущенным")
    args = parser.parse_args()

    only = set(args.only) if args.only else {"lint", "build-test", "security", "package", "deploy"}
    is_pr = args.event == "pull_request"

    started = time.time()
    print(color("CI · локальный прогон", BOLD))
    print(f"  событие: {args.event}   сервисы: {', '.join(SERVICES)}")
    print(f"  каталог: {ROOT}")
    if is_pr:
        print(f"  {DIM}package и deploy-staging пропускаются: в CI так же для Pull Request{RESET}")

    jobs: list[Job] = []

    if "lint" in only:
        jobs.append(job_lint())
        if jobs[-1].status != "success":
            print(color("\nlint упал — остальные стадии не запускаются (needs)", RED))
            return summary(jobs)

    test_jobs: list[Job] = []
    if "build-test" in only:
        header("build-test — матрица из трёх сервисов (параллельно)")
        results: dict[str, Job] = {}
        with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
            futures = {service: pool.submit(job_build_test, service, True) for service in SERVICES}
            for service, future in futures.items():
                results[service] = future.result()

        for service in SERVICES:
            job = results[service]
            mark = color("✓", GREEN) if job.status == "success" else color("✗", RED)
            note = pytest_summary(job)
            print(f"  {mark} {job.name:<34} {job.seconds:>5.1f}s  {DIM}{note}{RESET}")
            if job.status != "success":
                for step in job.steps:
                    if step.code != 0:
                        print(indent(step.output.strip(), "      "))
            test_jobs.append(job)
        jobs.extend(test_jobs)
        if any(job.status != "success" for job in test_jobs):
            print(color("\nbuild-test упал — package и deploy-staging не запускаются (needs)", RED))
            return summary(jobs)

    if "security" in only:
        jobs.append(job_security())
        hard_fail = any(step.code != 0 and not step.skipped for step in jobs[-1].steps)
        if hard_fail:
            print(color("\nsecurity упал — package и deploy-staging не запускаются (needs)", RED))
            return summary(jobs)

    if "package" in only:
        if is_pr:
            skipped = Job("package")
            skipped.skipped_reason = "event=pull_request (if: github.event_name != 'pull_request')"
            jobs.append(skipped)
        else:
            header("package — docker build ×3 (в CI: build + push в GHCR)")
            results: dict[str, Job] = {}
            with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
                futures = {service: pool.submit(job_package, service, True) for service in SERVICES}
                for service, future in futures.items():
                    results[service] = future.result()
            package_jobs = [results[s] for s in SERVICES]
            for job in package_jobs:
                mark = color("✓", GREEN) if job.status == "success" else color("✗", RED)
                print(f"  {mark} {job.name:<34} {job.seconds:>5.1f}s")
                if job.status != "success":
                    for step in job.steps:
                        if step.code != 0:
                            print(indent(step.output.strip(), "      "))
            jobs.extend(package_jobs)
            if any(job.status != "success" for job in package_jobs):
                return summary(jobs)

    if "deploy" in only:
        if is_pr:
            skipped = Job("deploy-staging")
            skipped.skipped_reason = "event=pull_request (if: github.ref == 'refs/heads/main')"
            jobs.append(skipped)
        elif args.no_deploy:
            skipped = Job("deploy-staging")
            skipped.skipped_reason = "--no-deploy"
            jobs.append(skipped)
        else:
            jobs.append(job_deploy(keep=args.keep))

    code = summary(jobs)
    print(f"  {DIM}всего: {time.time() - started:.1f}s{RESET}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
