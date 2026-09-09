"""Concrete Automation adapter wiring the four automation modules together."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from report_downloader.automation import browser, download, filters, report


class PlaywrightAutomation:
    """Implements the worker.Automation protocol against Playwright."""

    def launch(self, *, headless: bool, downloads_dir: Path):
        return browser.launch(headless=headless, downloads_dir=downloads_dir)

    def goto(self, page, url: str) -> None:
        page.goto(url, wait_until="load")
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass

    def is_login(self, page) -> bool:
        return browser.is_login_screen(page)

    def login(self, page, *, username: str, password: str) -> None:
        browser.login(page, username=username, password=password)

    def open_report(self, context, page, link_text: str):
        return report.open_report(context, page, link_text=link_text)

    def wait_for_ready(self, page) -> None:
        download.wait_for_ready(page)

    def set_client(self, page, client: str) -> None:
        filters.set_client(page, client)

    def set_dates(self, page, start: date, end: date, indices: tuple[int, ...]) -> None:
        filters.set_dates(page, start, end, indices)

    def run_and_download(
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
    ) -> Path:
        return download.run_report_and_download(
            page,
            client=client,
            start_date=start_date,
            output_dir=output_dir,
            filename_suffix=filename_suffix,
        )

    def download_excel(
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
    ) -> Path:
        return download.download_excel_result(
            page,
            client=client,
            start_date=start_date,
            output_dir=output_dir,
            filename_suffix=filename_suffix,
        )

    def disconnect(self, page) -> bool:
        return browser.disconnect(page)

    def close_page(self, page) -> None:
        try:
            page.close()
        except Exception:
            pass
